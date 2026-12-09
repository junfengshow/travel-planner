from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from travel.destinations import ORIGINS
from travel.evaluations.models import CaseInfo

Scenario = Literal["missing-requirements", "normal-plan", "budget-replan", "locked-flight-edit",
                   "stay-timeout", "impossible-budget", "custom-plan"]
AssertionField = Literal["status", "days", "total_minor", "activity_count", "has_stay", "question_count"]
PlanStatus = Literal["ready", "partial", "conflict"]
Count = Annotated[int, Field(strict=True, ge=0)]

DEFAULT_BUDGET_YUAN = 10000
DEFAULT_BUDGETS = {"budget-replan": 8000, "impossible-budget": 500}
DEFAULT_EDIT_TEXT = "保持航班，换一家便宜的酒店"

ASSERTION_LABELS: dict[AssertionField, str] = {
    "status": "行程状态", "days": "行程天数", "total_minor": "总费用（分）", "activity_count": "活动数量",
    "has_stay": "安排了住宿", "question_count": "追问字段数量",
}


class CaseAssertion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: AssertionField
    operator: Literal["eq", "gte", "lte"] = "eq"
    expected: Count | StrictBool | PlanStatus

    @model_validator(mode="after")
    def validate_expectation(self):
        if self.field == "status":
            valid = isinstance(self.expected, str) and self.operator == "eq"
        elif self.field == "has_stay":
            valid = isinstance(self.expected, bool) and self.operator == "eq"
        else:
            valid = type(self.expected) is int
        if not valid:
            raise ValueError("断言的比较方式或预期值与所选字段不匹配。")
        return self


class CaseDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=100)
    scenario: Scenario
    origin: str = "北京"
    days: int = Field(default=4, ge=3, le=5)
    travelers: int = Field(default=2, ge=1, le=20)
    budget_yuan: int | None = Field(default=None, ge=1, le=1000000)
    edit_text: str | None = Field(default=None, min_length=1, max_length=300)
    assertions: list[CaseAssertion] = Field(default_factory=list, max_length=20)

    @field_validator("origin")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        if value not in ORIGINS:
            raise ValueError("请选择受支持的出发地。")
        return value

    @model_validator(mode="after")
    def validate_scenario(self):
        if self.edit_text is not None and self.scenario != "locked-flight-edit":
            raise ValueError("修改指令仅适用于锁定航班后换酒店场景。")
        if self.scenario == "custom-plan" and not self.assertions:
            raise ValueError("自定义用例至少需要一条断言。")
        if any((assertion.field == "question_count") != (self.scenario == "missing-requirements")
               for assertion in self.assertions):
            raise ValueError("请选择适用于当前场景的断言字段。")
        return self

    @property
    def budget(self) -> int:
        return self.budget_yuan or DEFAULT_BUDGETS.get(self.scenario, DEFAULT_BUDGET_YUAN)


class CaseDefinition(CaseDraft):
    id: str
    revision: int = 1

    def info(self) -> CaseInfo:
        return CaseInfo(id=self.id, title=self.title, revision=self.revision)


class CaseUpdate(CaseDraft):
    revision: int = Field(ge=1)
