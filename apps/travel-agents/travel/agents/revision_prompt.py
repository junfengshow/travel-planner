import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, StringConstraints

MAX_PROMPT_LENGTH = 8000
DEFAULT_SYSTEM_PROMPT = (
    "将旅行修改请求解析成一个 JSON 对象。scope 取 stay/transport/activity/budget。"
    "可选字段 day(1–5), cheaper, area, mode(train/flight), target_id, replace_id, lighter,"
    "budget_yuan, clear_hotel_filters。仅引用已知候选 ID。"
    "一天安排少一点填 lighter；无法确定操作时返回空对象。"
)


class RevisionPromptInput(BaseModel):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_PROMPT_LENGTH)] | None


class RevisionPromptView(BaseModel):
    content: str
    default_content: str = DEFAULT_SYSTEM_PROMPT
    max_length: int = MAX_PROMPT_LENGTH
    model_enabled: bool


class RevisionPromptSettings:
    def __init__(self, filename: Path):
        self.filename = filename
        with closing(sqlite3.connect(self.filename)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS revision_prompt (
                    id INTEGER PRIMARY KEY CHECK (id = 1), content TEXT NOT NULL
                )
            """)

    def current(self) -> str:
        with closing(sqlite3.connect(self.filename)) as connection:
            row = connection.execute("SELECT content FROM revision_prompt WHERE id = 1").fetchone()
        return row[0] if row else DEFAULT_SYSTEM_PROMPT

    def save(self, content: str | None) -> str:
        with closing(sqlite3.connect(self.filename)) as connection, connection:
            if content is None:
                # 删除覆盖值后，继续沿用程序内置提示词。
                connection.execute("DELETE FROM revision_prompt WHERE id = 1")
                return DEFAULT_SYSTEM_PROMPT
            connection.execute("""
                INSERT INTO revision_prompt (id, content) VALUES (1, ?)
                ON CONFLICT(id) DO UPDATE SET content = excluded.content
            """, (content,))
        return content
