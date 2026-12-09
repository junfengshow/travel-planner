import sqlite3
from contextlib import closing

from travel.logs import MAX_CURSOR
from travel.logs.execution import ExecutionRun, ExecutionSummary, LoggedExecution


class AgentLogStore:
    def __init__(self, filename: str):
        self.filename = filename
        with closing(sqlite3.connect(filename)) as connection, connection:
            # 第一步，获取写锁后检查旧表，避免多个进程重复迁移。
            connection.execute("BEGIN IMMEDIATE")
            columns = connection.execute("PRAGMA table_info(trip_runs)").fetchall()
            legacy = any(column[1] == "trip_id" and column[3] for column in columns)
            if legacy:
                connection.execute("ALTER TABLE trip_runs RENAME TO legacy_trip_runs")

            # 第二步，允许未生成行程的执行独立保存，并按执行 ID 查询。
            connection.execute("""
                CREATE TABLE IF NOT EXISTS trip_runs (
                    trip_id TEXT, run_id TEXT NOT NULL PRIMARY KEY, body TEXT NOT NULL,
                    log_cleared INTEGER NOT NULL DEFAULT 0
                )
            """)
            if legacy:
                connection.execute("""
                    INSERT INTO trip_runs (trip_id, run_id, body)
                    SELECT trip_id, run_id, body FROM legacy_trip_runs ORDER BY rowid
                """)
                connection.execute("DROP TABLE legacy_trip_runs")
            elif columns and not any(column[1] == "log_cleared" for column in columns):
                connection.execute("ALTER TABLE trip_runs ADD COLUMN log_cleared INTEGER NOT NULL DEFAULT 0")
            connection.execute("CREATE INDEX IF NOT EXISTS trip_runs_by_trip ON trip_runs (trip_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS trip_runs_by_log_visibility ON trip_runs (log_cleared)")

    def list_trip_runs(self, trip_id: str) -> list[ExecutionSummary]:
        with closing(sqlite3.connect(self.filename)) as connection:
            rows = connection.execute(
                "SELECT json_remove(body, '$.input', '$.steps', '$.error') FROM trip_runs WHERE trip_id = ?",
                (trip_id,),
            ).fetchall()
        return [ExecutionSummary.model_validate_json(row[0]) for row in rows]

    def get_trip_run(self, trip_id: str, run_id: str) -> ExecutionRun | None:
        with closing(sqlite3.connect(self.filename)) as connection:
            row = connection.execute("SELECT body FROM trip_runs WHERE trip_id = ? AND run_id = ?",
                                     (trip_id, run_id)).fetchone()
        return ExecutionRun.model_validate_json(row[0]) if row else None

    def list(self, limit: int, before: int | None) -> list[tuple[int, LoggedExecution]]:
        with closing(sqlite3.connect(self.filename)) as connection:
            rows = connection.execute("""
                SELECT rowid, json_set(json_remove(body, '$.input', '$.steps', '$.error'), '$.trip_id', trip_id)
                FROM trip_runs WHERE log_cleared = 0 AND rowid < coalesce(?, ?)
                ORDER BY rowid DESC LIMIT ?
            """, (before, MAX_CURSOR, limit)).fetchall()
        return [(row_id, LoggedExecution.model_validate_json(body)) for row_id, body in rows]

    def get(self, run_id: str) -> ExecutionRun | None:
        with closing(sqlite3.connect(self.filename)) as connection:
            row = connection.execute("SELECT body FROM trip_runs WHERE run_id = ? AND log_cleared = 0",
                                     (run_id,)).fetchone()
        return ExecutionRun.model_validate_json(row[0]).log_details() if row else None

    def clear(self) -> None:
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            # 独立日志直接删除，关联行程的执行记录保留给版本详情。
            connection.execute("DELETE FROM trip_runs WHERE trip_id IS NULL")
            connection.execute("UPDATE trip_runs SET log_cleared = 1 WHERE log_cleared = 0")

    @staticmethod
    def insert(connection: sqlite3.Connection, trip_id: str | None, run: ExecutionRun) -> None:
        connection.execute("INSERT INTO trip_runs (trip_id, run_id, body) VALUES (?, ?, ?)",
                           (trip_id, run.id, run.model_dump_json()))

    def append(self, trip_id: str | None, run: ExecutionRun) -> None:
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            self.insert(connection, trip_id, run)
