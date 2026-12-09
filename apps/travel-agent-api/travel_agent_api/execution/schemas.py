"""Pydantic 定义执行摘要、完整记录和步骤，SQLite 与 SSE 使用同一套字段。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from ..llm.client import TokenUsage
from ..planning.schemas import Itinerary

Status = Literal["running", "completed", "failed", "cancelled"]
Source = Literal["agent", "local", "fallback"]
StepKind = Literal["model", "tool", "local"]


class ExecutionStep(BaseModel):
    kind: StepKind
    name: str
    round: int | None = None
    call_id: str | None = None
    started_ms: int
    duration_ms: int | None = None
    status: Status = "running"
    arguments: JsonValue = None
    output: JsonValue = None
    usage: TokenUsage | None = None
    error: str | None = None


class ExecutionSummary(BaseModel):
    id: UUID
    session_id: UUID
    started_at: datetime
    updated_at: datetime
    duration_ms: int | None = None
    title: str
    status: Status = "running"
    source: Source | None = None
    model_calls: int = 0
    reported_calls: int = 0
    usage: TokenUsage | None = None


# 明细继承摘要，并追加原始输入、回复、结构化行程和执行步骤。
class ExecutionRun(ExecutionSummary):
    input: str
    output: str = ""
    itinerary: Itinerary | None = None
    steps: list[ExecutionStep] = Field(default_factory=list)
