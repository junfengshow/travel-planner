import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from time import perf_counter
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from travel.logs import MAX_CURSOR, logger

SYSTEM_LOG_LIMIT = 2000


class SystemLog(BaseModel):
    timestamp: datetime
    event: Literal["service_started", "service_stopped", "http_request"]
    level: Literal["info", "warning", "error"] = "info"
    request_id: str | None = None
    method: str | None = None
    route: str | None = None
    status_code: int | None = None
    duration_ms: int | None = None
    error_type: str | None = None


class SystemLogs:
    def __init__(self, filename: str):
        self.filename = filename
        with closing(sqlite3.connect(filename)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS system_logs (id INTEGER PRIMARY KEY, body TEXT NOT NULL)
            """)

    def write(self, entry: SystemLog) -> None:
        try:
            with closing(sqlite3.connect(self.filename)) as connection, connection:
                row = connection.execute("INSERT INTO system_logs (body) VALUES (?)", (entry.model_dump_json(),))
                connection.execute("DELETE FROM system_logs WHERE id <= ?", (row.lastrowid - SYSTEM_LOG_LIMIT,))
        except sqlite3.Error as error:
            logger.error("系统日志写入失败 (%s)", type(error).__name__)

    def list(self, limit: int, before: int | None) -> list[tuple[int, SystemLog]]:
        with closing(sqlite3.connect(self.filename)) as connection:
            rows = connection.execute("""
                SELECT id, body FROM system_logs WHERE id < coalesce(?, ?)
                ORDER BY id DESC LIMIT ?
            """, (before, MAX_CURSOR, limit)).fetchall()
        return [(row_id, SystemLog.model_validate_json(body)) for row_id, body in rows]

    def clear(self) -> None:
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            connection.execute("DELETE FROM system_logs")

    @asynccontextmanager
    async def lifespan(self, _app: FastAPI):
        await run_in_threadpool(self.write, SystemLog(timestamp=datetime.now(timezone.utc), event="service_started"))
        try:
            yield
        finally:
            await run_in_threadpool(self.write, SystemLog(timestamp=datetime.now(timezone.utc), event="service_stopped"))

    async def track_request(self, request: Request, call_next) -> Response:
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        request_id = request.state.request_id = uuid4().hex
        started = perf_counter()
        status = 500
        error_type = None
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            status = response.status_code
            return response
        except Exception as error:
            error_type = type(error).__name__
            raise
        finally:
            # 仅使用匹配到的路由模板，避免记录 URL 参数或请求内容。
            route = getattr(request.scope.get("route"), "path", None)
            if status >= 400 or not (route or "").startswith("/api/logs/"):
                level = "error" if status >= 500 else "warning" if status >= 400 else "info"
                entry = SystemLog(timestamp=datetime.now(timezone.utc), event="http_request", level=level,
                                  request_id=request_id, method=request.method, route=route, status_code=status,
                                  duration_ms=round((perf_counter() - started) * 1000), error_type=error_type)
                await run_in_threadpool(self.write, entry)
