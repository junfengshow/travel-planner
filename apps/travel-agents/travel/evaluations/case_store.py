import sqlite3
from contextlib import closing
from uuid import uuid4

from travel.evaluations.case_models import CaseDefinition, CaseDraft, CaseUpdate
from travel.evaluations.cases import CASES


class StaleCase(Exception):
    pass


class EvaluationCaseStore:
    def __init__(self, filename: str):
        self.filename = filename
        with closing(sqlite3.connect(filename)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'evaluation_cases'"
            ).fetchone()
            if not exists:
                connection.execute("CREATE TABLE evaluation_cases (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
                # 仅在首次建表时导入旧用例，保留用户清空用例集的结果。
                for name, template in CASES.items():
                    self.insert(connection, CaseDefinition(id=name, title=template.info.title, scenario=name))

    @staticmethod
    def insert(connection: sqlite3.Connection, entry: CaseDefinition) -> None:
        connection.execute("INSERT INTO evaluation_cases (id, body) VALUES (?, ?)",
                           (entry.id, entry.model_dump_json()))

    @staticmethod
    def read(connection: sqlite3.Connection, case_id: str) -> CaseDefinition | None:
        row = connection.execute("SELECT body FROM evaluation_cases WHERE id = ?", (case_id,)).fetchone()
        return CaseDefinition.model_validate_json(row[0]) if row else None

    def list(self) -> list[CaseDefinition]:
        with closing(sqlite3.connect(self.filename)) as connection:
            rows = connection.execute("SELECT body FROM evaluation_cases ORDER BY rowid").fetchall()
        return [CaseDefinition.model_validate_json(row[0]) for row in rows]

    def get(self, case_id: str) -> CaseDefinition | None:
        with closing(sqlite3.connect(self.filename)) as connection:
            return self.read(connection, case_id)

    def create(self, draft: CaseDraft) -> CaseDefinition:
        entry = CaseDefinition(id=uuid4().hex, **draft.model_dump())
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            self.insert(connection, entry)
        return entry

    def update(self, case_id: str, draft: CaseUpdate) -> CaseDefinition | None:
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            # 在同一次写事务中读取和更新版本，避免覆盖其他页面刚保存的配置。
            connection.execute("BEGIN IMMEDIATE")
            current = self.read(connection, case_id)
            if current is None:
                return None
            if current.revision != draft.revision:
                raise StaleCase
            fields = draft.model_dump(exclude={"revision"})
            if current.model_dump(exclude={"id", "revision"}) == fields:
                return current
            entry = CaseDefinition(id=case_id, revision=current.revision + 1, **fields)
            connection.execute("UPDATE evaluation_cases SET body = ? WHERE id = ?", (entry.model_dump_json(), case_id))
        return entry

    def delete(self, case_id: str, revision: int) -> bool:
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            current = self.read(connection, case_id)
            if current is None:
                return False
            if current.revision != revision:
                raise StaleCase
            connection.execute("DELETE FROM evaluation_cases WHERE id = ?", (case_id,))
        return True
