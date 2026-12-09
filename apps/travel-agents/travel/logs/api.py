import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Generic, TypeVar

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from travel.logs import MAX_CURSOR, logger
from travel.logs.agent_store import AgentLogStore
from travel.logs.execution import ExecutionRecorder, ExecutionRun, ExecutionSummary, LoggedExecution, Outcome, snapshot_run
from travel.logs.system import SystemLog, SystemLogs
from travel.models import Version
from travel.storage import Trips

PageItem = TypeVar("PageItem")


class LogPage(BaseModel, Generic[PageItem]):
    items: list[PageItem]
    next_cursor: int | None


def log_page(rows: list[tuple[int, PageItem]], limit: int) -> LogPage[PageItem]:
    page = rows[:limit]
    return LogPage(items=[item for _, item in page], next_cursor=page[-1][0] if len(rows) > limit else None)


def store_unversioned(trips: Trips, trace: ExecutionRecorder, status: Outcome, trip_id: str | None = None,
                      message: str | None = None) -> None:
    try:
        # 已存在的行程保留失败记录，未生成行程的执行可在运行日志中查询。
        linked_trip = trip_id if trip_id and trips.get(trip_id) else None
        run = trace.finish(status, error=message)
        trips.execution_logs.append(linked_trip, run if linked_trip else run.log_details())
    except sqlite3.Error as error:
        logger.error("Agent 执行日志写入失败 (%s)", type(error).__name__)


@contextmanager
def record_execution(trips: Trips, operation: str, request: Request, body: BaseModel,
                     trip_id: str | None = None) -> Iterator[ExecutionRecorder]:
    trace = ExecutionRecorder(operation, body.model_dump(mode="json", exclude_unset=True), request.state.request_id)
    try:
        with trace.activate():
            yield trace
    except Exception as error:
        message = str(error.detail) if isinstance(error, HTTPException) else "运行失败"
        store_unversioned(trips, trace, "failed", trip_id, message)
        raise


def register_log_routes(app: FastAPI, system: SystemLogs, agent: AgentLogStore) -> None:
    app.middleware("http")(system.track_request)

    @app.exception_handler(500)
    async def internal_error(request: Request, _error: Exception):
        request_id = getattr(request.state, "request_id", None)
        headers = {"X-Request-ID": request_id} if request_id else None
        return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)

    @app.get("/api/logs/system", response_model=LogPage[SystemLog])
    def system_logs(response: Response, limit: int = Query(25, ge=1, le=100),
                    before: int | None = Query(None, ge=1, le=MAX_CURSOR)):
        response.headers["Cache-Control"] = "no-store"
        return log_page(system.list(limit + 1, before), limit)

    @app.delete("/api/logs/system", status_code=204)
    def clear_system_logs():
        system.clear()
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.get("/api/logs/agent", response_model=LogPage[LoggedExecution])
    def agent_logs(response: Response, limit: int = Query(25, ge=1, le=100),
                   before: int | None = Query(None, ge=1, le=MAX_CURSOR)):
        response.headers["Cache-Control"] = "no-store"
        return log_page(agent.list(limit + 1, before), limit)

    @app.delete("/api/logs/agent", status_code=204)
    def clear_agent_logs():
        agent.clear()
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.get("/api/logs/agent/{run_id}", response_model=ExecutionRun)
    def agent_log(run_id: str, response: Response):
        run = agent.get(run_id)
        if run is None:
            raise HTTPException(404, "未找到该执行记录。")
        response.headers["Cache-Control"] = "no-store"
        return run


def register_trip_log_routes(app: FastAPI, trips: Trips, current: Callable[[str, int | None], Version]) -> None:
    @app.get("/api/trips/{trip_id}/runs", response_model=list[ExecutionSummary])
    async def trip_runs(trip_id: str, response: Response):
        current(trip_id, None)
        response.headers["Cache-Control"] = "no-store"
        runs = trips.execution_logs.list_trip_runs(trip_id)
        versions_with_runs = {run.version for run in runs}
        runs.extend(
            ExecutionSummary(id=f"version-{entry['number']}", version=entry["number"],
                             operation="snapshot", started_at=entry["created_at"],
                             status=entry["status"], source="snapshot")
            for entry in trips.list(trip_id) if entry["number"] not in versions_with_runs
        )
        return sorted(runs, key=lambda run: run.started_at, reverse=True)

    @app.get("/api/trips/{trip_id}/runs/{run_id}", response_model=ExecutionRun)
    async def trip_run(trip_id: str, run_id: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        if run_id.startswith("version-") and run_id[8:].isdigit():
            return snapshot_run(current(trip_id, int(run_id[8:])))
        run = trips.execution_logs.get_trip_run(trip_id, run_id)
        if not run:
            raise HTTPException(404, "未找到该执行记录。")
        return run
