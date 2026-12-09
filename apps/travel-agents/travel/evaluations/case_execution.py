from dataclasses import replace
from datetime import timedelta
from operator import eq, ge, le

import httpx

from travel.evaluations.case_models import ASSERTION_LABELS, CaseAssertion, CaseDefinition
from travel.evaluations.cases import CASES, CaseOutput, EvaluationCase, check, generate, locked_flight_edit, plan_status, yes_no
from travel.evaluations.models import CheckResult
from travel.models import TripInput

COMPARISONS = {"eq": ("", eq), "gte": ("至少 ", ge), "lte": ("最多 ", le)}


def assertion_value(assertion: CaseAssertion, output: CaseOutput) -> int | bool | str | None:
    if assertion.field == "question_count" and output.intake is not None:
        return len(output.intake.questions)
    if output.itinerary is None:
        return None
    plan = output.itinerary.plan
    return {
        "status": plan.status, "days": len(plan.days), "total_minor": plan.total_minor,
        "activity_count": len(plan.activities), "has_stay": plan.stay is not None,
    }.get(assertion.field)


def value_label(value: int | bool | str | None) -> str:
    if value is None:
        return "无结果"
    if isinstance(value, str):
        return plan_status(value)
    if isinstance(value, bool):
        return yes_no(value)
    return str(value)


def evaluate_assertion(assertion: CaseAssertion, output: CaseOutput) -> CheckResult:
    actual = assertion_value(assertion, output)
    prefix, compare = COMPARISONS[assertion.operator]
    return check(ASSERTION_LABELS[assertion.field], prefix + value_label(assertion.expected), value_label(actual),
                 actual is not None and compare(actual, assertion.expected))


def prepare_case(definition: CaseDefinition) -> EvaluationCase:
    async def run(client: httpx.AsyncClient, draft: TripInput) -> CaseOutput:
        # 第一步，将本次运行使用的样例日期与已保存的用例输入合并。
        inputs = draft.model_copy(update={
            "origin": definition.origin,
            "end_date": draft.start_date + timedelta(days=definition.days - 1),
            "travelers": definition.travelers,
            "budget_yuan": definition.budget,
        })
        # 第二步，执行选定的场景，再补充用户配置的断言。
        if definition.scenario == "custom-plan":
            output = CaseOutput([], await generate(client, inputs))
        elif definition.scenario == "locked-flight-edit" and definition.edit_text:
            output = await locked_flight_edit(client, inputs, command=definition.edit_text)
        else:
            output = await CASES[definition.scenario].run(client, inputs)
        return replace(output, checks=[*output.checks, *(evaluate_assertion(a, output) for a in definition.assertions)])

    return EvaluationCase(definition.info(), run)
