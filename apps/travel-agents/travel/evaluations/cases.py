from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta

import httpx

from travel.evaluations.case_models import DEFAULT_BUDGET_YUAN, DEFAULT_EDIT_TEXT
from travel.evaluations.models import CaseInfo, CheckResult
from travel.models import Intake, TripInput, Version

@dataclass(frozen=True)
class CaseOutput:
    checks: list[CheckResult]
    itinerary: Version | None = None
    revision_request: str | None = None
    intake: Intake | None = None


def sample_trip(today: date) -> TripInput:
    # 固定周四出行，候选一致，同时满足需求 Agent 对未来日期的校验。
    first = today + timedelta(days=14)
    first += timedelta(days=(3 - first.weekday()) % 7)
    return TripInput(origin="北京", destination="杭州", start_date=first, end_date=first + timedelta(days=3),
                     travelers=2, budget_yuan=DEFAULT_BUDGET_YUAN, interests=["自然风光", "历史人文", "茶文化"])


async def request(client: httpx.AsyncClient, path: str, body: dict | None = None):
    response = await (client.get(path) if body is None else client.post(path, json=body))
    response.raise_for_status()
    return response.json()


async def generate(client: httpx.AsyncClient, draft: TripInput) -> Version:
    return Version.model_validate(await request(client, "/api/trips", draft.model_dump(mode="json", exclude_none=True)))


async def revise(client: httpx.AsyncClient, version: Version, action: str, **fields) -> Version:
    body = {"base_version": version.number, **fields}
    return Version.model_validate(await request(client, f"/api/trips/{version.trip_id}/{action}", body))


def check(label: str, expected: str, actual: str, passed: bool) -> CheckResult:
    return CheckResult(label=label, expected=expected, actual=actual, passed=passed)


def equal(label: str, expected: str | int, actual: str | int) -> CheckResult:
    return check(label, str(expected), str(actual), expected == actual)


def yes_no(value: bool) -> str:
    return "是" if value else "否"


def money(minor: int) -> str:
    return f"¥{minor / 100:,.2f}"


def plan_status(status: str) -> str:
    return {"ready": "可用", "partial": "部分结果", "conflict": "存在冲突"}[status]


async def missing_requirements(client: httpx.AsyncClient, draft: TripInput) -> CaseOutput:
    body = {"origin": draft.origin, "destination": draft.destination}
    intake = Intake.model_validate(await request(client, "/api/requirements", body))
    questions = {"start_date": "出发日期", "end_date": "返程日期", "travelers": "人数", "budget_yuan": "总预算"}
    return CaseOutput([
        equal("可进入规划", "否", yes_no(intake.requirements is not None)),
        check("补充字段", "、".join(questions), "、".join(questions.get(key, key) for key in intake.questions) or "无",
              set(intake.questions) == set(questions)),
    ], intake=intake)


async def normal_plan(client: httpx.AsyncClient, draft: TripInput) -> CaseOutput:
    version = await generate(client, draft)
    plan = version.plan
    scheduled = [day.date for day in plan.days]
    expected = [draft.start_date + timedelta(days=index) for index in range((draft.end_date - draft.start_date).days + 1)]
    hard_issues = [issue.reason for issue in plan.issues if issue.severity == "hard"]
    amounts = [cost.quote.amount_minor for cost in plan.costs if cost.quote.currency == "CNY"]
    total = sum(amount or 0 for amount in amounts)
    budget = version.requirements.budget_yuan * 100
    complete = plan.cost_complete and bool(amounts) and len(amounts) == len(plan.costs) and None not in amounts
    return CaseOutput([
        equal("行程状态", "可用", plan_status(plan.status)),
        check("行程日期", "、".join(map(str, expected)), "、".join(map(str, scheduled)) or "无", scheduled == expected),
        equal("往返班次数", 2, len(plan.legs)),
        equal("硬约束问题", "无", "；".join(hard_issues) or "无"),
        check("费用汇总", f"报价完整，合计 {money(total)}", f"{'报价完整' if complete else '报价不完整'}，合计 {money(plan.total_minor)}",
              complete and plan.total_minor == total),
        check("预算上限", f"不超过 {money(budget)}", money(plan.total_minor), plan.total_minor <= budget),
    ], version)


async def budget_replan(client: httpx.AsyncClient, draft: TripInput) -> CaseOutput:
    version = await generate(client, draft)
    first, *replans = version.attempts
    rounds = len(replans)
    nodes = replans[0].stages if replans else []
    stages = {"transport": "交通", "stay": "住宿", "activity": "活动", "itinerary": "行程", "check": "检查"}
    final = version.plan
    budget = version.requirements.budget_yuan * 100
    return CaseOutput([
        check("首轮预算差额", "超过预算", money(first.plan.budget_gap_minor), first.plan.budget_gap_minor > 0),
        check("自动重排轮数", "1–2 轮", f"{rounds} 轮", 1 <= rounds <= 2),
        check("首轮重排节点", "住宿、行程、检查", "、".join(stages.get(node, node) for node in nodes) or "无",
              nodes == ["stay", "itinerary", "check"]),
        equal("重排后状态", "可用", plan_status(final.status)),
        check("重排后总费用", f"不超过 {money(budget)}", money(final.total_minor),
              final.cost_complete and final.total_minor <= budget and final.budget_gap_minor == 0),
    ], version)


async def locked_flight_edit(client: httpx.AsyncClient, draft: TripInput,
                             command: str = DEFAULT_EDIT_TEXT) -> CaseOutput:
    original = await generate(client, draft)
    outbound = next(leg for leg in original.plan.legs if leg.slot == "outbound")
    locked = await revise(client, original, "lock", item_id=outbound.id, locked=True)
    edited = await revise(client, locked, "edit", text=command)
    versions = await request(client, f"/api/trips/{edited.trip_id}/versions")
    history = [version["number"] for version in versions]
    stay, replacement = original.plan.stay, edited.plan.stay
    retained = outbound.mode == "flight" and edited.plan.legs == original.plan.legs and any(
        pin.leg == outbound for pin in edited.locks
    )
    return CaseOutput([
        equal("换酒店后状态", "可用", plan_status(edited.plan.status)),
        equal("航班与锁定保留", "是", yes_no(retained)),
        check("替换住宿", "更换为另一家酒店", f"{stay.name if stay else '无'} → {replacement.name if replacement else '无'}",
              bool(stay and replacement and stay.id != replacement.id)),
        check("总费用变化", "降低", money(edited.plan.total_minor - original.plan.total_minor),
              edited.plan.total_minor < original.plan.total_minor),
        check("版本历史", "V3、V2、V1", "、".join(f"V{number}" for number in history), history == [3, 2, 1]),
    ], edited, command)


async def stay_timeout(client: httpx.AsyncClient, draft: TripInput) -> CaseOutput:
    partial = await generate(client, draft.model_copy(update={"simulate_timeout": "stay"}))
    retry = await revise(client, partial, "refresh")
    plan, refreshed = partial.plan, retry.plan
    timeout = any(notice.scope == "stay" and notice.code == "timeout" for notice in plan.notices)
    return CaseOutput([
        equal("超时后的状态", "部分结果", plan_status(plan.status)),
        equal("住宿超时信号", "是", yes_no(timeout and plan.stay is None and not plan.cost_complete)),
        check("保留其他供应商结果", "2 个班次，至少 1 个活动", f"{len(plan.legs)} 个班次，{len(plan.activities)} 个活动",
              len(plan.legs) == 2 and bool(plan.activities)),
        equal("重查后状态", "可用", plan_status(refreshed.status)),
        equal("补齐住宿且保留班次", "是", yes_no(refreshed.stay is not None and refreshed.legs == plan.legs)),
    ], retry)


async def impossible_budget(client: httpx.AsyncClient, draft: TripInput) -> CaseOutput:
    version = await generate(client, draft)
    plan = version.plan
    return CaseOutput([
        equal("行程状态", "存在冲突", plan_status(plan.status)),
        equal("重排后仍有预算问题", "是", yes_no(plan.budget_gap_minor > 0 and any(
            issue.code == "budget" and issue.severity == "hard" for issue in plan.issues
        ))),
        equal("停止于重排上限", 2, len(version.attempts) - 1),
    ], version)


@dataclass(frozen=True)
class EvaluationCase:
    info: CaseInfo
    run: Callable[[httpx.AsyncClient, TripInput], Awaitable[CaseOutput]]


CASES = {
    name: EvaluationCase(CaseInfo(id=name, title=title), run)
    for name, title, run in (
        ("missing-requirements", "需求缺失时追问", missing_requirements),
        ("normal-plan", "生成四天行程", normal_plan),
        ("budget-replan", "超预算自动重排", budget_replan),
        ("locked-flight-edit", "锁定航班后换酒店", locked_flight_edit),
        ("stay-timeout", "住宿供应商超时与重查", stay_timeout),
        ("impossible-budget", "预算无法满足时停止重排", impossible_budget),
    )
}
