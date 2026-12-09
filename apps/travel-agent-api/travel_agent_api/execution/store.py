"""用 Python 标准库 sqlite3 保存执行记录和会话删除标记。"""

import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

from .schemas import ExecutionRun, ExecutionSummary


class ExecutionStore:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS chat_executions (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, started_at TEXT NOT NULL,
                    summary TEXT NOT NULL, detail TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS chat_executions_session
                  ON chat_executions (session_id, started_at DESC);
                CREATE TABLE IF NOT EXISTS deleted_chat_sessions (
                    session_id TEXT PRIMARY KEY
                );
            """)

    def write(self, run: ExecutionRun) -> bool:
        # Pydantic 按摘要字段移除输入输出和步骤，列表读取时只解析摘要 JSON。
        summary = run.model_dump_json(include=set(ExecutionSummary.model_fields))
        with closing(sqlite3.connect(self.path)) as connection, connection:
            # 在写入语句中检查删除标记，防止正在运行的旧请求恢复已删除的会话。
            cursor = connection.execute(
                """
                INSERT INTO chat_executions (id, session_id, started_at, summary, detail)
                SELECT ?, ?, ?, ?, ?
                WHERE NOT EXISTS (SELECT 1 FROM deleted_chat_sessions WHERE session_id = ?)
                ON CONFLICT(id) DO UPDATE SET summary = excluded.summary, detail = excluded.detail
                """,
                (
                    str(run.id),
                    str(run.session_id),
                    run.started_at.isoformat(),
                    summary,
                    run.model_dump_json(by_alias=True),
                    str(run.session_id),
                ),
            )
            return cursor.rowcount > 0

    def delete_session(self, session_id: UUID) -> None:
        session = str(session_id)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("PRAGMA secure_delete = ON")
            # 删除标记与清理在同一事务，避免运行中的请求重新写回旧会话。
            connection.execute(
                "INSERT OR IGNORE INTO deleted_chat_sessions (session_id) VALUES (?)",
                (session,),
            )
            connection.execute("DELETE FROM chat_executions WHERE session_id = ?", (session,))

    def list_session(self, session_id: UUID) -> list[ExecutionSummary]:
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute(
                "SELECT summary FROM chat_executions WHERE session_id = ? ORDER BY started_at DESC",
                (str(session_id),),
            ).fetchall()
        return [ExecutionSummary.model_validate_json(row[0]) for row in rows]

    def get(self, session_id: UUID, run_id: UUID) -> ExecutionRun | None:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT detail FROM chat_executions WHERE session_id = ? AND id = ?",
                (str(session_id), str(run_id)),
            ).fetchone()
        return ExecutionRun.model_validate_json(row[0]) if row else None
