"""收集一轮聊天的模型调用、工具结果、输出与耗时，并在步骤变化时更新持久化记录。"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID, uuid4

import httpx
from pydantic import JsonValue

from ..llm.client import TokenUsage
from ..planning.schemas import Itinerary
from .schemas import ExecutionRun, ExecutionStep, Status, StepKind
from .store import ExecutionStore


class SessionDeleted(Exception):
    pass


class ExecutionRecorder:
    def __init__(self, session_id: UUID, user_input: str, store: ExecutionStore | None = None):
        # 会话 ID 归组多轮聊天，每轮另有执行 ID。UTC 用于展示时间，perf_counter 用于算耗时。
        started_at = datetime.now(UTC)
        self.run = ExecutionRun(
            id=uuid4(),
            session_id=session_id,
            started_at=started_at,
            updated_at=started_at,
            title=" ".join(user_input.split())[:100],
            input=user_input,
        )
        self.started = perf_counter()
        self.store = store
        if store is not None and not store.write(self.run):
            raise SessionDeleted

    @contextmanager
    def step(
        self,
        kind: StepKind,
        name: str,
        *,
        round: int | None = None,
        call_id: str | None = None,
        arguments: JsonValue = None,
    ) -> Iterator[ExecutionStep]:
        # 第一步，记录步骤起点，先保存运行状态，供执行过程页面展示。
        started = perf_counter()
        step = ExecutionStep(
            kind=kind,
            name=name,
            round=round,
            call_id=call_id,
            started_ms=_milliseconds(self.started, started),
            arguments=arguments,
        )
        self.run.steps.append(step)
        self._write()
        # 第二步，落盘后才开始计时。退出 with 时根据异常或工具错误写入状态和耗时。
        started = perf_counter()
        try:
            yield step
        except (asyncio.CancelledError, GeneratorExit):
            step.status = "cancelled"
            raise
        except Exception as error:
            step.status = "failed"
            # HTTPX 状态异常只保存 HTTP 状态码，其余异常记录类型，便于定位失败环节。
            step.error = (
                f"HTTP {error.response.status_code}"
                if isinstance(error, httpx.HTTPStatusError)
                else type(error).__name__
            )
            raise
        else:
            step.status = "failed" if step.error else "completed"
        finally:
            step.duration_ms = _milliseconds(started)
            self._write()

    def observe(self, event: str, data: dict) -> None:
        # 文本增量先累积在内存，步骤结束或本轮结束时一起落盘。
        if event == "delta":
            self.run.output += data["text"]
        if event == "plan":
            self.run.itinerary = Itinerary.model_validate(data)

    def finish(self, status: Status) -> None:
        self.run.status = status
        self.run.duration_ms = _milliseconds(self.started)
        self._write()

    def _write(self) -> None:
        model_steps = [step for step in self.run.steps if step.kind == "model"]
        reported = [step.usage for step in model_steps if step.usage is not None]
        self.run.model_calls = len(model_steps)
        self.run.reported_calls = len(reported)
        # 只累加服务实际返回的 Token 字段，缺失值继续保留为空。
        totals = {}
        for field in TokenUsage.model_fields:
            values = [getattr(usage, field) for usage in reported]
            numbers = [value for value in values if value is not None]
            if numbers:
                totals[field] = sum(numbers)
        self.run.usage = TokenUsage(**totals) if totals else None
        self.run.updated_at = datetime.now(UTC)
        if self.store is not None:
            self.store.write(self.run)


def _milliseconds(started: float, end: float | None = None) -> int:
    return round(((perf_counter() if end is None else end) - started) * 1000)
