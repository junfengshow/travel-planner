from datetime import date, datetime, timezone
from inspect import isawaitable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from travel.agents.check import CheckAgent
from travel.agents.itinerary import ItineraryAgent
from travel.agents.requirements import RequirementsAgent
from travel.agents.search import ActivityAgent, SearchResult, StayAgent, TransportAgent
from travel.logs.execution import safe_payload, trace_step
from travel.models import (
    Adjustment, Attempt, Intake, Issue, Notice, Pin, Plan, Pools, Requirements, Scope, TripInput,
)
from travel.providers.contracts import Providers, Search
from travel.routes import RouteTool, expired

SEARCH_SCOPES = ("transport", "stay", "activity")
PARTIAL_CODES = {"missing_transport", "missing_stay", "missing_activity", "missing_price", "expired_quote"}


class State(TypedDict, total=False):
    draft: TripInput
    intake: Intake
    req: Requirements
    locks: list[Pin]
    providers: Providers
    now: datetime
    pools: Pools
    plan: Plan
    attempts: list[Attempt]
    notices: list[Notice]
    scopes: set[Scope]
    economy: set[Scope]
    refresh: set[Scope]
    out_transport: SearchResult | None
    out_stay: SearchResult | None
    out_activity: SearchResult | None
    adjustment: Adjustment
    stages: list[str]
    max_replans: int
    repair_dates: set[date]
    avoid: set[str]


def expired_scopes(plan: Plan, now: datetime) -> set[Scope]:
    return {cost.category for cost in plan.costs if cost.category != "meals" and
            expired(cost.quote.expires_at, now)}


def intake_node(state: State) -> dict:
    if "req" in state:
        return {}
    intake = RequirementsAgent().run(state["draft"])
    return {"intake": intake, "req": intake.requirements, "locks": intake.locks}


def lookup_query(state: State, scope: Scope) -> Search:
    ids = tuple(pin.id for pin in state["locks"] if pin.scope == scope and
                expired((pin.leg or pin.stay or pin.activity).quote.expires_at, state["now"]))
    return Search(state["req"], state["now"], scope in state["economy"], ids)


async def transport_node(state: State) -> dict:
    query = lookup_query(state, "transport")
    fixed = {pin.slot for pin in state["locks"] if pin.leg and pin.id not in query.ids}
    change = state.get("adjustment")
    mode = change.mode if change and change.scope == "transport" and not query.ids else None
    slots = tuple(slot for slot in ("outbound", "return") if slot not in fixed)
    return {"out_transport": await TransportAgent(state["providers"]).run(query, slots, mode)}


async def stay_node(state: State) -> dict:
    return {"out_stay": await StayAgent(state["providers"]).run(lookup_query(state, "stay"))}


async def activity_node(state: State) -> dict:
    return {"out_activity": await ActivityAgent(state["providers"]).run(lookup_query(state, "activity"))}


def dispatch(state: State):
    if not state.get("req"):
        return END
    needed = []
    if "transport" in state["scopes"]:
        fixed = [pin for pin in state["locks"] if pin.leg]
        if len(fixed) < 2 or lookup_query(state, "transport").ids:
            needed.append("transport")
    if "stay" in state["scopes"] and (not any(pin.stay for pin in state["locks"]) or lookup_query(state, "stay").ids):
        needed.append("stay")
    if "activity" in state["scopes"]:
        needed.append("activity")
    return [Send(scope, state) for scope in needed] or "itinerary"


async def itinerary_node(state: State) -> dict:
    # 第一步，将本轮实际返回的候选合并进共享状态，失败时保留已有候选。
    pools = state["pools"].model_copy(deep=True)
    locks = list(state["locks"])
    notices = list(state["notices"])
    stages = []
    for scope in SEARCH_SCOPES:
        if scope not in state["scopes"] or (result := state.get(f"out_{scope}")) is None:
            continue
        stages.append(scope)
        notices = [notice for notice in notices if notice.scope != scope]
        if result.notice:
            notices.append(result.notice)
            continue
        setattr(pools, scope, result.items)
        by_id = {item.id: item for item in result.items}
        for index, pin in enumerate(locks):
            if pin.scope != scope or not expired((pin.leg or pin.stay or pin.activity).quote.expires_at, state["now"]):
                continue
            key = {"transport": "leg", "stay": "stay", "activity": "activity"}[scope]
            original = getattr(pin, key)
            item = by_id.get(pin.id)
            if item and not expired(item.quote.expires_at, state["now"]):
                # 用户锁定的是订单和时段。重新查询只能更新原项目的报价。
                locks[index] = pin.model_copy(update={key: original.model_copy(update={"quote": item.quote})})
            else:
                notices.append(Notice(scope=scope, code="refresh_missing", item_ids=[pin.id],
                                      message=f"锁定项目「{original.name}」暂时无法刷新报价，已保留原订单。"))

    # 第二步，重算受影响行程，复用未过期的已有市内路线。
    scopes = set(state["scopes"])
    refresh = state["refresh"]
    change = state.get("adjustment")
    previous = state.get("plan")
    route_tool = RouteTool(state["providers"], state["req"], state["now"], previous, refresh="route" in refresh)
    if previous:
        failed = {notice.scope for notice in notices if notice.code in ("timeout", "unavailable")}
        scopes -= failed
    locked_activities = {pin.id for pin in locks if pin.activity}
    plan = await ItineraryAgent().run(state["req"], pools, locks, route_tool, scopes, state["economy"],
                                      previous, change, len(state["attempts"]), refresh,
                                      state["repair_dates"], state["avoid"], locked_activities)
    notices = [notice for notice in notices if notice.scope != "route"]
    if route_tool.notice:
        notices.append(route_tool.notice)
    plan.notices = notices
    return {"plan": plan, "pools": pools, "locks": locks, "notices": notices,
            "out_transport": None, "out_stay": None, "out_activity": None, "stages": stages}


def check_node(state: State) -> dict:
    plan = state["plan"]
    plan.issues = CheckAgent().run(state["req"], plan, state["locks"], state["now"])
    change = state.get("adjustment")
    if change and change.target_id and not state["attempts"]:
        chosen = {leg.id for leg in plan.legs} | {item.id for item in plan.activities}
        if plan.stay:
            chosen.add(plan.stay.id)
        if change.target_id not in chosen:
            plan.issues.append(Issue(code="target_unavailable", severity="warning", item_ids=[change.target_id],
                                     reason="指定备选项没有可用时段或已下架，请换一个备选项。"))
    hard = [issue for issue in plan.issues if issue.severity == "hard"]
    if any(issue.code in PARTIAL_CODES for issue in hard):
        plan.cost_complete = False
    plan.status = "conflict" if any(issue.code not in PARTIAL_CODES for issue in hard) else (
        "partial" if hard or plan.notices else "ready")
    attempt = Attempt(number=len(state["attempts"]), stages=[*state["stages"], "itinerary", "check"], plan=plan)
    return {"plan": plan, "attempts": [*state["attempts"], attempt]}


def retry(state: State):
    # 第三步，按问题定向回环。预算每轮只尝试一个可调环节，锁定项目不参与降价。
    if len(state["attempts"]) > state["max_replans"]:
        return END
    scopes, economy = set(), set(state["economy"])
    budget_activity = False
    refresh, repair_dates, avoid = set(), set(), set()
    hard = [issue for issue in state["plan"].issues if issue.severity == "hard"]
    for issue in hard:
        if issue.code == "budget":
            options = [scope for scope in issue.rerun if scope not in economy]
            if options:
                scopes.add(options[0])
                economy.add(options[0])
                budget_activity |= options[0] == "activity"
        elif issue.code == "expired_quote":
            scopes.update(issue.rerun)
            refresh.update(issue.rerun)
        else:
            scopes.update(issue.rerun)
            if issue.date and "activity" in issue.rerun:
                repair_dates.add(issue.date)
            if {"transport", "stay"}.intersection(issue.rerun):
                avoid.update(issue.item_ids)
    if budget_activity:
        repair_dates.clear()
    # 供应商超时保留部分结果，由用户决定何时主动重试该供应商。
    failed = {notice.scope for notice in state["notices"] if notice.code in ("timeout", "unavailable")}
    scopes -= failed
    if not scopes:
        return END
    return Send("prepare_retry", state | {"scopes": scopes, "economy": economy,
                                           "refresh": refresh,
                                           "repair_dates": repair_dates, "avoid": avoid})


def prepare_retry(state: State):
    return {key: state[key] for key in ("scopes", "economy", "refresh", "repair_dates", "avoid")}


def trace_node(name, node):
    async def run(state: State):
        if name == "requirements":
            return node(state)
        with trace_step("agent", name, round_number=len(state["attempts"])) as step:
            result = node(state)
            if isawaitable(result):
                result = await result
            if step is not None:
                if name in SEARCH_SCOPES:
                    candidates = result[f"out_{name}"]
                    step.output = safe_payload({"candidate_ids": [item.id for item in candidates.items],
                                                "notice": candidates.notice})
                    if candidates.notice:
                        step.status = "timeout" if candidates.notice.code == "timeout" else "error"
                elif name == "itinerary":
                    step.output = safe_payload(result["plan"])
                elif name == "check":
                    plan = result["plan"]
                    step.output = safe_payload({"status": plan.status, "total_minor": plan.total_minor,
                                                "budget_gap_minor": plan.budget_gap_minor,
                                                "issues": plan.issues, "notices": plan.notices})
                else:
                    step.output = safe_payload(result)
            return result
    return run


builder = StateGraph(State)
for name, node in (
    ("requirements", intake_node), ("transport", transport_node), ("stay", stay_node),
    ("activity", activity_node), ("itinerary", itinerary_node), ("check", check_node),
    ("prepare_retry", prepare_retry),
):
    builder.add_node(name, trace_node(name, node))
builder.add_edge(START, "requirements")
for node in ("requirements", "prepare_retry"):
    builder.add_conditional_edges(node, dispatch, ["transport", "stay", "activity", "itinerary", END])
for node in SEARCH_SCOPES:
    builder.add_edge(node, "itinerary")
builder.add_edge("itinerary", "check")
builder.add_conditional_edges("check", retry, ["prepare_retry", END])
graph = builder.compile()


async def execute(providers: Providers, max_replans: int = 2, now: datetime | None = None, **initial) -> State:
    return await graph.ainvoke({"providers": providers, "now": now or datetime.now(timezone.utc), "pools": Pools(),
                               "attempts": [], "notices": [], "scopes": set(SEARCH_SCOPES), "economy": set(),
                               "refresh": set(), "repair_dates": set(), "avoid": set(),
                               "max_replans": max_replans} | initial)
