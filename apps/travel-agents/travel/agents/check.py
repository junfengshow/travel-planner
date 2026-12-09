from datetime import datetime, timedelta

from travel.agents.itinerary import localize, transfer_buffer
from travel.destinations import LAKE, valid_local
from travel.models import Issue, Pin, Plan, Requirements, Scope
from travel.providers.demo import km_between
from travel.routes import expired


def money(amount: int) -> str:
    return f"¥{amount / 100:,.2f}".removesuffix(".00")


class CheckAgent:
    def run(self, req: Requirements, plan: Plan, locks: list[Pin], now: datetime) -> list[Issue]:
        issues: list[Issue] = []

        def report(code, reason, *, severity="hard", day=None, ids=(), rerun=(), adjustable=()):
            issues.append(Issue(code=code, severity=severity, reason=reason, date=day, item_ids=list(ids),
                                rerun=list(rerun), adjustable=list(adjustable)))

        locked = {pin.id for pin in locks}
        legs = {leg.id: leg for leg in plan.legs}
        activities = {item.id: item for item in plan.activities}
        events = {event.id: event for day in plan.days for event in day.events}
        # 第一步，校验价格口径、交通班次、住宿覆盖与锁定项目。
        if plan.budget_gap_minor:
            adjustable = [scope for scope, enabled in (
                ("stay", not any(pin.stay for pin in locks)),
                ("activity", any(item.id not in locked for item in plan.activities)),
                ("transport", any(leg.id not in locked for leg in plan.legs)),
            ) if enabled]
            report("budget", f"已知费用 {money(plan.total_minor)}，超出预算 {money(plan.budget_gap_minor)}。",
                   ids=[cost.id for cost in plan.costs if cost.category in adjustable], rerun=adjustable,
                   adjustable=[*({"stay": "调整未锁定酒店", "activity": "替换收费活动", "transport": "更换未锁定班次"}[x]
                                 for x in adjustable), "提高总预算"])
        for slot, caption in (("outbound", "去程"), ("return", "返程")):
            if not any(leg.slot == slot for leg in plan.legs):
                report("missing_transport", f"缺少{caption}交通班次和报价。", rerun=["transport"],
                       adjustable=["补充已订班次", "重新查询跨城交通"])
        if not plan.stay:
            report("missing_stay", "缺少符合条件的住宿报价，住宿费尚未计入。", rerun=["stay"],
                   adjustable=["调整住宿区域、房型、距离、每晚预算或退改条件"])
        if not plan.activities:
            report("missing_activity", "缺少有可用时段的活动。", rerun=["activity"], adjustable=["重查活动", "调整旅行时段"])
        for leg in plan.legs:
            expected = req.start_date if leg.slot == "outbound" else req.end_date
            if localize(leg.start).date() != expected or localize(leg.end).date() != expected:
                report("travel_date", f"{leg.name} 的抵离日期与旅行日期不符。", day=expected, ids=[leg.id],
                       rerun=[] if leg.id in locked else ["transport"],
                       adjustable=["核对已订班次日期"] if leg.id in locked else ["更换班次"])
        if stay := plan.stay:
            nights = req.days - 1
            conditions = [
                (stay.checkin <= req.start_date and stay.checkout >= req.end_date, "入住日期未覆盖全部晚数"),
                (stay.capacity >= req.travelers, "房间容量不足"),
                (stay.tax_included, "房价含税总额待确认"),
                (not req.hotel_area or req.hotel_area in stay.place.area, "住宿区域不符"),
                (not req.room_type or req.room_type in stay.room_type, "房型不符"),
                (not req.hotel_max_km or km_between(LAKE, stay.place) <= req.hotel_max_km, "距湖滨超过限制"),
                (not req.refundable_only or stay.refundable is True, "未确认符合免费取消要求"),
                (not req.hotel_max_night or (
                    stay.quote.currency == "CNY" and stay.quote.amount_minor is not None
                    and stay.quote.amount_minor <= req.hotel_max_night * 100 * nights
                ), "每晚住宿费用超限或待确认"),
            ]
            for valid, reason in conditions:
                if not valid:
                    report("stay_constraint", f"{stay.name}：{reason}。", ids=[stay.id], day=req.start_date,
                           rerun=[] if stay.id in locked else ["stay"], adjustable=["核对订单或调整住宿条件"])
            checkin = events["hotel-checkin"]
            checkout = events[f"hotel-start-{req.days}"]
            if checkin.end.timetz().replace(tzinfo=None) > stay.checkin_until or checkout.end.timetz().replace(tzinfo=None) > stay.checkout_until:
                report("stay_hours", f"{stay.name} 的入住或退房时间超过酒店办理窗口。", ids=[stay.id],
                       day=req.start_date if checkin.end.timetz().replace(tzinfo=None) > stay.checkin_until else req.end_date,
                       rerun=[] if stay.id in locked else ["stay"], adjustable=["与酒店确认办理时间"])
        for pin in locks:
            if pin.leg:
                preserved = pin.leg == legs.get(pin.id)
            elif pin.stay:
                preserved = pin.stay == plan.stay
            else:
                event = events.get(pin.id)
                preserved = (event is not None and pin.activity == activities.get(pin.id)
                             and event.start == pin.window.start and event.end == pin.window.end)
            if not preserved:
                report("lock", "锁定项目的内容或时间未被保留，请核对旅行日期和订单。",
                       day=localize(pin.window.start).date() if pin.window else None, ids=[pin.id],
                       adjustable=["更正已订项目或解锁后修改"])

        # 第二步，逐日核对时区、时间重叠、换乘和营业窗口，并定位体验问题。
        for day in plan.days:
            active = []
            routed = []
            for index, event in enumerate(day.events):
                scope: Scope = {"outbound": "transport", "return": "transport", "activity": "activity", "stay": "stay"}[event.kind]
                rerun = [] if event.item_id in locked else [scope]
                if not valid_local(event.start) or not valid_local(event.end):
                    report("timezone", f"{event.name} 的时区与 {req.timezone} 不一致。",
                           day=day.date, ids=[event.item_id], rerun=rerun, adjustable=["核对时间和时区"])
                start, end = localize(event.start), localize(event.end)
                if start > end or start.date() != day.date or end.date() != day.date:
                    report("event_time", f"{event.name} 的时间顺序或所属日期不正确。",
                           day=day.date, ids=[event.item_id], rerun=rerun, adjustable=["核对项目时间"])
                if event.kind == "activity":
                    item = activities[event.item_id]
                    if not any(valid_local(w.start) and valid_local(w.end) and
                               w.start <= start and end <= w.end for w in item.windows):
                        report("opening_hours", f"{event.name} 不在营业或预约窗口内。",
                               day=day.date, ids=[event.item_id], rerun=rerun, adjustable=["调整活动日期或时段"])
                    active.append(event)
                if index == 0:
                    continue
                first = day.events[index - 1]
                ids = [first.item_id, event.item_id]
                flex_activity = any(e.kind == "activity" and e.item_id not in locked for e in (first, event))
                flexible: list[Scope] = ["activity"] if flex_activity else [
                    ({"outbound": "transport", "return": "transport", "activity": "activity", "stay": "stay"}[e.kind])
                    for e in (first, event) if e.item_id not in locked
                ]
                available = (start - localize(first.end)).total_seconds() / 60
                buff = transfer_buffer(first, event, legs)
                route = event.route_before
                required = route.required_minutes if route else buff
                if available < 0:
                    report("overlap", f"{first.name} 与 {event.name} 的时间重叠。",
                           day=day.date, ids=ids, rerun=list(dict.fromkeys(flexible)), adjustable=["修改时段或解锁冲突项目"])
                elif available < required or (route is None and (first.arrival or first.place).id != event.place.id):
                    report("connection", f"{first.name} 到 {event.name} 需要 {required} 分钟，当前间隔 {int(available)} 分钟。",
                           day=day.date, ids=ids, rerun=list(dict.fromkeys(flexible)), adjustable=["延长换乘时间或更换项目"])
                if route:
                    routed.append(event)
            transfer_minutes = sum(item.route_before.route.minutes for item in routed)
            activity_minutes = sum((localize(e.end) - localize(e.start)) // timedelta(minutes=1) for e in active)
            if len(active) >= 4 or activity_minutes + transfer_minutes > 410:
                report("dense", "当天活动和市内交通占时偏长，可减少一站。",
                       severity="warning", day=day.date, ids=[e.item_id for e in [*active, *routed]], rerun=["activity"])
            for first, middle, last in zip(active, active[1:], active[2:]):
                a, b, c = first.place, middle.place, last.place
                if km_between(a, c) < 2 and min(km_between(a, b), km_between(b, c)) > 3:
                    report("backtrack", "活动路线跨区后又返回附近区域。",
                           severity="warning", day=day.date, ids=[first.item_id, middle.item_id, last.item_id], rerun=["activity"])
            effort = sum(activities[item.item_id].effort for item in active)
            walking_km = sum(e.route_before.route.km for e in routed if e.route_before.route.mode == "步行")
            if effort >= 5 or walking_km >= 6:
                report("effort", "活动累计体力负担较高，建议预留休息时间。",
                       severity="warning", day=day.date, ids=[e.item_id for e in [*active, *routed]], rerun=["activity"])

        # 第三步，正式报价必须有有效期。过期金额仍保留在版本中，供用户核对。
        for cost in plan.costs:
            quote = cost.quote
            rerun = [cost.category] if cost.category != "meals" else []
            if expired(quote.expires_at, now) or (quote.status == "live" and quote.expires_at is None):
                report("expired_quote", f"{cost.label} 的报价已过期或有效期待确认。", ids=[cost.id],
                       rerun=rerun, adjustable=["重新查询报价"])
            if (quote.amount_minor is None or quote.status == "pending" or quote.currency != "CNY"
                    or quote.queried_at.utcoffset() is None):
                report("missing_price", f"{cost.label} 的人民币金额或报价信息待确认。", ids=[cost.id],
                       rerun=[] if cost.id in locked else rerun, adjustable=["确认含税金额与币种"])
        return issues
