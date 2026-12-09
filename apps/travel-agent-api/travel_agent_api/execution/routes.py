"""FastAPI 提供按会话查阅执行摘要、打开单轮详情以及删除会话的接口。"""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Response

from .schemas import ExecutionRun, ExecutionSummary
from .store import ExecutionStore


def execution_router(executions: ExecutionStore) -> APIRouter:
    router = APIRouter(prefix="/sessions")

    @router.delete("/{session_id}", status_code=204)
    def delete_session(session_id: UUID) -> Response:
        executions.delete_session(session_id)
        return Response(status_code=204)

    @router.get("/{session_id}/runs")
    def list_runs(session_id: UUID, response: Response) -> list[ExecutionSummary]:
        response.headers["Cache-Control"] = "no-store"
        return executions.list_session(session_id)

    @router.get("/{session_id}/runs/{run_id}")
    def get_run(session_id: UUID, run_id: UUID, response: Response) -> ExecutionRun:
        response.headers["Cache-Control"] = "no-store"
        run = executions.get(session_id, run_id)
        if run is None:
            raise HTTPException(404, "没有找到这条会话执行记录。")
        return run

    return router
