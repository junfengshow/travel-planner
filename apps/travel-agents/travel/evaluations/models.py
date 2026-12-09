from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CaseInfo(BaseModel):
    id: str
    title: str
    revision: int = 1


class CheckResult(BaseModel):
    label: str
    expected: str
    actual: str
    passed: bool


class DimensionScore(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    score: int = Field(strict=True, ge=1, le=5)
    reason: str = Field(min_length=1, max_length=240)


class JudgeFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    preference_fit: DimensionScore
    pacing: DimensionScore
    routing: DimensionScore
    practicality: DimensionScore
    summary: str = Field(min_length=1, max_length=360)


class JudgeScore(BaseModel):
    status: Literal["scored"] = "scored"
    score: float
    feedback: JudgeFeedback
    duration_ms: int


class JudgeUnavailable(BaseModel):
    status: Literal["skipped", "error"]
    message: str


JudgeResult = JudgeScore | JudgeUnavailable


class LangfuseRun(BaseModel):
    synced_count: int
    error: str | None = None


class CaseResult(BaseModel):
    case: CaseInfo
    status: Literal["passed", "failed", "error"]
    duration_ms: int
    checks: list[CheckResult]
    error: str | None = None
    judge: JudgeResult | None = None
    trace_id: str | None = None


class JudgeRunSummary(BaseModel):
    model: str
    rubric_version: str
    average_score: float | None
    scored_count: int
    error_count: int


class EvaluationSummary(BaseModel):
    id: str
    request_id: str
    started_at: datetime
    duration_ms: int
    passed_count: int
    failed_count: int
    error_count: int
    judge: JudgeRunSummary | None = None
    langfuse: LangfuseRun | None = None


class EvaluationRun(EvaluationSummary):
    results: list[CaseResult]
