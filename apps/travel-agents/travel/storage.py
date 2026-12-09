from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from travel.logs.agent_store import AgentLogStore
from travel.logs.execution import ExecutionRun
from travel.models import Version


class StaleVersion(Exception):
    pass


class Trips:
    def __init__(self, filename: str):
        self.filename = filename
        Path(filename).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(filename)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS versions (
                    trip_id TEXT NOT NULL, number INTEGER NOT NULL, body TEXT NOT NULL,
                    PRIMARY KEY (trip_id, number)
                )
            """)
        self.execution_logs = AgentLogStore(filename)

    def get(self, trip_id: str, number: int | None = None) -> Version | None:
        with closing(sqlite3.connect(self.filename)) as connection:
            if number is None:
                row = connection.execute(
                    "SELECT body FROM versions WHERE trip_id = ? ORDER BY number DESC LIMIT 1", (trip_id,)
                ).fetchone()
            else:
                row = connection.execute("SELECT body FROM versions WHERE trip_id = ? AND number = ?",
                                         (trip_id, number)).fetchone()
        return Version.model_validate_json(row[0]) if row else None

    def list(self, trip_id: str) -> list[dict]:
        with closing(sqlite3.connect(self.filename)) as connection:
            rows = connection.execute("""
                SELECT number, json_extract(body, '$.reason'), json_extract(body, '$.created_at'),
                       json_extract(body, '$.plan.total_minor'), json_extract(body, '$.plan.status'),
                       json_extract(body, '$.price_delta_minor')
                FROM versions WHERE trip_id = ? ORDER BY number DESC
            """, (trip_id,)).fetchall()
        keys = ["number", "reason", "created_at", "total_minor", "status", "price_delta_minor"]
        return [dict(zip(keys, row)) for row in rows]

    def append(self, version: Version, run: ExecutionRun | None = None) -> None:
        # 锁内比较最新版本并提交。检查和供应商请求在事务外执行。
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT MAX(number) FROM versions WHERE trip_id = ?",
                                     (version.trip_id,)).fetchone()
            if (row[0] or 0) + 1 != version.number:
                raise StaleVersion
            connection.execute("INSERT INTO versions VALUES (?, ?, ?)",
                               (version.trip_id, version.number, version.model_dump_json()))
            if run:
                # 复用版本事务，确保行程版本和对应的执行记录一起提交。
                self.execution_logs.insert(connection, version.trip_id, run)
