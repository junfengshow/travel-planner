import sqlite3
from contextlib import closing

from travel.evaluations.models import EvaluationRun, EvaluationSummary


class EvaluationStore:
    def __init__(self, filename: str):
        self.filename = filename
        with closing(sqlite3.connect(filename)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS evaluation_runs (id TEXT NOT NULL PRIMARY KEY, body TEXT NOT NULL)
            """)

    def append(self, run: EvaluationRun) -> None:
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            connection.execute("INSERT INTO evaluation_runs (id, body) VALUES (?, ?)",
                               (run.id, run.model_dump_json()))

    def list(self, limit: int) -> list[EvaluationSummary]:
        with closing(sqlite3.connect(self.filename)) as connection:
            rows = connection.execute("""
                SELECT json_remove(body, '$.results') FROM evaluation_runs ORDER BY rowid DESC LIMIT ?
            """, (limit,)).fetchall()
        return [EvaluationSummary.model_validate_json(row[0]) for row in rows]

    def get(self, run_id: str) -> EvaluationRun | None:
        with closing(sqlite3.connect(self.filename)) as connection:
            row = connection.execute("SELECT body FROM evaluation_runs WHERE id = ?", (run_id,)).fetchone()
        return EvaluationRun.model_validate_json(row[0]) if row else None
