"""内置提示词和 SQLite 覆盖值。Pydantic 校验编辑请求并定义返回给前端的提示词数据。"""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

PromptId = Literal["planning", "conversation"]

DEFAULT_PLANNING_PROMPT = """你是中文旅行规划 Agent。根据用户提供的城市、日期、人数、总预算和偏好安排单目的地旅行。
自行决定要调用的查询工具。遇到本地资料覆盖的目的地优先参考工具数据。工具无覆盖时，可以依据可靠的通识提供建议，
将需要实地核实的信息写入 notices。不要编造班次号、票价、余票、营业时间、餐馆或预约结果。告知用户如何实际核对。
异地行程提供去程和返程，按实际地理位置和用户偏好选择 mode。同城行程的 transport 使用空数组。
按用户天数安排，每天至少一个景点和一种有代表性的特色美食，写出用餐片区及推荐理由。规划同片区景点，
明确交通与换乘建议，往返日留足时间。activities 中的 time 为当地建议时间，必须递增且格式为 HH:mm。
如果预算存在，优先选择与预算匹配的交通与景点；预算分配由程序计算。
如果有饮食、体力或无障碍要求，给出贴合的建议，对需要商家或景区确认的信息保持明确。用 submit_itinerary 完成提交。"""

DEFAULT_CONVERSATION_PROMPT = """这是一段旅行聊天。用户要规划行程而缺少出发地或目的地时，用一句话询问缺少的信息。明确同城出游时两地填同一城市。
用户只咨询旅行问题时，可以简洁回答。拿到日期、人数、预算和出行偏好时记下来。
未给天数时默认 3 天，未给人数时默认 1 人，可选日期和预算留空。行程支持 1–7 天。
收到修改请求时保留此前未要求更改的旅行条件，修改后提交完整的新行程。可以先用一句话说明安排，具体行程放进工具参数。
提交工具含 trip 和 itinerary，分别填写旅行需求与计划。面向用户的回复使用 Markdown，可按需要用标题、列表或表格组织信息。"""


@dataclass(frozen=True)
class AgentPrompts:
    planning: str = DEFAULT_PLANNING_PROMPT
    conversation: str = DEFAULT_CONVERSATION_PROMPT

    @property
    def chat(self) -> str:
        # 行程接口只使用规划提示词，聊天还补充追问、修改行程和输出格式的规则。
        return f"{self.planning}\n{self.conversation}"


DEFAULT_PROMPTS = AgentPrompts()
PROMPT_LABELS: dict[PromptId, str] = {"planning": "规划提示词", "conversation": "对话补充提示词"}


class PromptInput(BaseModel):
    content: str = Field(min_length=1, max_length=16_000)


class PromptView(BaseModel):
    id: PromptId
    name: str
    content: str
    default_content: str
    customized: bool


class PromptSettings:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS agent_prompts (
                    id TEXT PRIMARY KEY, content TEXT NOT NULL
                )
            """)

    def current(self) -> AgentPrompts:
        # 每次模型请求都读取覆盖值，缺少的条目使用对应的内置文本。
        with closing(sqlite3.connect(self.path)) as connection:
            rows = dict(connection.execute("SELECT id, content FROM agent_prompts"))
        return AgentPrompts(
            planning=rows.get("planning", DEFAULT_PROMPTS.planning),
            conversation=rows.get("conversation", DEFAULT_PROMPTS.conversation),
        )

    def save(self, prompt_id: PromptId, content: str) -> PromptView:
        content = content.strip()
        if not content:
            raise ValueError("提示词不能为空。")
        with closing(sqlite3.connect(self.path)) as connection, connection:
            if content == getattr(DEFAULT_PROMPTS, prompt_id):
                # 保存默认文本时删除覆盖记录，后续使用内置版本。
                connection.execute("DELETE FROM agent_prompts WHERE id = ?", (prompt_id,))
            else:
                connection.execute(
                    """
                    INSERT INTO agent_prompts (id, content) VALUES (?, ?)
                    ON CONFLICT(id) DO UPDATE SET content = excluded.content
                    """,
                    (prompt_id, content),
                )
        return prompt_view(prompt_id, content)


def prompt_view(prompt_id: PromptId, content: str) -> PromptView:
    default = getattr(DEFAULT_PROMPTS, prompt_id)
    return PromptView(
        id=prompt_id,
        name=PROMPT_LABELS[prompt_id],
        content=content,
        default_content=default,
        customized=content != default,
    )
