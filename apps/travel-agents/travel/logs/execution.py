"""记录 Agent 步骤和工具调用，提供脱敏后的执行轨迹。"""

from asyncio import CancelledError
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from time import perf_counter
from typing import Literal
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from pydantic import BaseModel, Field, JsonValue
from pydantic_core import to_jsonable_python

from travel.models import Version

Outcome = Literal["ready", "partial", "conflict", "failed", "needs_input"]
StepStatus = Literal["ok", "error", "timeout", "fallback", "snapshot", "cancelled"]
Redacted = {"authorization", "cookie", "set_cookie", "api_key", "apikey", "access_token",
            "refresh_token", "token", "password", "secret", "reasoning_content"}


class ExecutionStep(BaseModel):
    id: int
    parent_id: int | None = None
    kind: Literal["agent", "tool", "snapshot"]
    name: str
    round: int | None = None
    started_at: datetime | None = None
    duration_ms: int | None = None
    status: StepStatus = "ok"
    input: JsonValue = None
    output: JsonValue = None
    error: str | None = None


class ExecutionSummary(BaseModel):
    id: str
    request_id: str | None = None
    version: int | None = None
    operation: str
    started_at: datetime
    duration_ms: int | None = None
    status: Outcome
    source: Literal["recorded", "snapshot"] = "recorded"


class ExecutionRun(ExecutionSummary):
    input: JsonValue = None
    steps: list[ExecutionStep] = Field(default_factory=list)
    error: str | None = None

    def log_details(self) -> "ExecutionRun":
        # 运维日志只使用步骤、状态和耗时。行程详情保留已脱敏的业务轨迹。
        steps = [step.model_copy(update={"input": None, "output": None}) for step in self.steps]
        return self.model_copy(update={"input": None, "steps": steps, "error": None})


class LoggedExecution(ExecutionSummary):
    trip_id: str | None


def safe_payload(value) -> JsonValue:
    """只记录业务字段，凭据、推理内容和 URL 的签名参数不写入轨迹。"""
    def clean(data):
        if isinstance(data, dict):
            return {key: clean(item) for key, item in data.items()
                    if key.lower().replace("-", "_") not in Redacted}
        if isinstance(data, list):
            return [clean(item) for item in data]
        if isinstance(data, str) and data.startswith(("https://", "http://")):
            try:
                url = urlsplit(data)
            except ValueError:
                return data
            return urlunsplit((url.scheme, url.netloc.rsplit("@", 1)[-1], url.path, "", ""))
        return data
    return clean(to_jsonable_python(value))


_active: ContextVar["ExecutionRecorder | None"] = ContextVar("execution_recorder", default=None)
_parent: ContextVar[tuple[int | None, int | None]] = ContextVar("execution_parent", default=(None, None))
_captured: ContextVar[dict[str, ExecutionRun] | None] = ContextVar("captured_executions", default=None)


@contextmanager
def capture_execution_runs():
    # 评测用例经过实际 API 时收集记录，临时数据库回收后仍可导出。
    runs: dict[str, ExecutionRun] = {}
    token = _captured.set(runs)
    try:
        yield runs
    finally:
        _captured.reset(token)


class ExecutionRecorder:
    def __init__(self, operation: str, input_data, request_id: str | None = None):
        self.id = uuid4().hex
        self.request_id = request_id
        self.operation = operation
        self.input = safe_payload(input_data)
        self.started_at = datetime.now(timezone.utc)
        self.tick = perf_counter()
        self.steps: list[ExecutionStep] = []

    @contextmanager
    def activate(self):
        token = _active.set(self)
        try:
            yield self
        finally:
            _active.reset(token)

    def finish(self, status: Outcome, version: int | None = None, error: str | None = None) -> ExecutionRun:
        run = ExecutionRun(id=self.id, request_id=self.request_id, operation=self.operation, started_at=self.started_at,
                           duration_ms=round((perf_counter() - self.tick) * 1000),
                           status=status, version=version, input=self.input, steps=self.steps, error=error)
        captured = _captured.get()
        if captured is not None:
            captured[run.id] = run
        return run


def active_execution() -> ExecutionRecorder | None:
    return _active.get()


@contextmanager
def trace_step(kind: Literal["agent", "tool"], name: str, input_data=None, round_number: int | None = None):
    recorder = _active.get()
    if recorder is None:
        yield None
        return
    parent_id, inherit_round = _parent.get()
    step = ExecutionStep(id=len(recorder.steps) + 1, parent_id=parent_id, kind=kind, name=name,
                         round=round_number if round_number is not None else inherit_round,
                         started_at=datetime.now(timezone.utc), input=safe_payload(input_data))
    recorder.steps.append(step)
    token = _parent.set((step.id, step.round))
    start = perf_counter()
    try:
        yield step
    except CancelledError:
        step.status = "cancelled"
        raise
    except Exception as error:
        step.status = "error"
        response = getattr(error, "response", None)
        step.error = f"HTTP {response.status_code}" if response is not None else type(error).__name__
        raise
    finally:
        step.duration_ms = round((perf_counter() - start) * 1000)
        _parent.reset(token)


def snapshot_run(version: Version) -> ExecutionRun:
    steps = [
        ExecutionStep(id=index, kind="snapshot", name="attempt", round=attempt.number, status="snapshot",
                      output=safe_payload({"stages": attempt.stages, "plan": attempt.plan}))
        for index, attempt in enumerate(version.attempts, 1)
    ]
    steps.append(ExecutionStep(id=len(steps) + 1, kind="snapshot", name="candidates", status="snapshot",
                               output=safe_payload(version.pools)))
    return ExecutionRun(id=f"version-{version.number}", version=version.number,
                        operation="snapshot", started_at=version.created_at, status=version.plan.status,
                        source="snapshot", steps=steps,
                        input=safe_payload({"reason": version.reason, "requirements": version.requirements,
                                            "locks": version.locks, "changes": version.changes}))
