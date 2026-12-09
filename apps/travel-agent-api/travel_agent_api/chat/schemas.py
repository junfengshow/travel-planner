"""Pydantic 定义聊天请求和工具输入，工具参数的 JSON Schema 也由这些模型生成。"""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from ..planning.schemas import Contract, Draft, Itinerary, Name, TripRequest


class ChatMessage(Contract):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4500)
    itinerary: Itinerary | None = None


# 消息按时间顺序传入，最后一条用户消息触发本轮回复。
class ChatRequest(Contract):
    session_id: UUID | None = None
    messages: list[ChatMessage] = Field(min_length=1, max_length=24)

    @model_validator(mode="after")
    def validate_messages(self):
        if self.messages[-1].role != "user":
            raise ValueError("请在对话末尾提供一条用户消息。")
        return self


class DestinationQuery(Contract):
    destination: Name


class Submission(Contract):
    trip: TripRequest
    itinerary: Draft
