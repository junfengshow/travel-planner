from datetime import date, datetime, timedelta, timezone

from travel.agents.search import price
from travel.destinations import local, valid_local
from travel.models import (
    Activity, Adjustment, Cost, Day, Event, Leg, Pin, Plan, Pools, Quote, Requirements, Scope, Stay, TZ,
)
from travel.providers.demo import km_between
from travel.routes import RouteTool, expired


def localize(value: datetime) -> datetime:
    return value.astimezone(TZ) if value.utcoffset() is not None else value.replace(tzinfo=TZ)


def transfer_buffer(first: Event, second: Event, legs: dict[str, Leg]) -> int:
    before, after = legs.get(first.item_id), legs.get(second.item_id)
    if before:
        return 45 if before.mode == "flight" else 20
    if after:
        return 120 if after.mode == "flight" else 40
    return 0 if first.place.id == second.place.id else 8


class ItineraryAgent:
    async def run(
        self, req: Requirements, pools: Pools, locks: list[Pin], routes: RouteTool,
        scopes: set[Scope], economy: set[Scope], previous: Plan | None, change: Adjustment | None,
        batch: int, refresh: set[Scope], repair_dates: set[date], avoid: set[str], locked_activities: set[str],
    ) -> Plan:
        # 第一步，保留已锁定项目和本轮范围之外的跨城交通、住宿。
        pins = {pin.slot: pin for pin in locks if pin.slot != "activity"}
        old_legs = {leg.slot: leg for leg in previous.legs} if previous else {}
        mode = change.mode if change and change.scope == "transport" else None
        legs = [leg for slot in ("outbound", "return") if (leg := self.pick_leg(
            slot, pools, pins, old_legs.get(slot), scopes, economy, routes.now, mode,
            change if batch == 0 else None, "transport" in refresh, avoid,
        ))]
        stay = self.pick_stay(pools, pins, previous.stay if previous else None, scopes,
                              economy, routes.now, change if batch == 0 else None, "stay" in refresh, avoid)
        flights = {leg.id: leg for leg in legs}
        # 第二步，用每日固定事件划分可用窗口，再逐段查询市内路线和换乘缓冲。
        activity_pins = [pin for pin in locks if pin.activity and pin.window]
        pool = {item.id: item for item in pools.activity if not expired(item.quote.expires_at, routes.now)}
        if previous and "activity" not in scopes:
            pool.update({item.id: item for item in previous.activities if item.id not in pool})
        pool.update({pin.id: pin.activity for pin in activity_pins})
        used = {pin.id for pin in activity_pins}
        previous_days = {day.date: day for day in previous.days} if previous else {}
        reserved = {event.item_id for day in previous_days.values() for event in day.events if event.kind == "activity"}
        days = []
        def edits_day(day, index):
            if not previous:
                return True
            if "activity" not in scopes:
                return False
            if repair_dates:
                return day in repair_dates
            if change and change.scope == "activity" and change.day and batch == 0:
                return change.day == index + 1
            return True

        selective = bool(repair_dates) or bool(change and change.day and batch == 0)
        if previous and "activity" not in refresh:
            prior_items = {item.id: item for item in previous.activities}
            for index, day in enumerate(previous.days):
                if not edits_day(day.date, index):
                    for event in day.events:
                        if event.kind == "activity" and event.item_id not in locked_activities:
                            pool[event.item_id] = prior_items[event.item_id]
        for index in range(req.days):
            day = req.start_date + timedelta(days=index)
            events = await self.anchors(req, day, index, legs, stay, activity_pins, routes)
            old = previous_days.get(day)
            targeted = edits_day(day, index)
            replace_id = change.replace_id if targeted and batch == 0 and change and change.scope == "activity" else None
            keep_for_refresh = "activity" in refresh and "activity" not in economy and not change
            if old and (not targeted or keep_for_refresh or replace_id):
                events.extend(self.keep_activities(old, pool, used, exclude=replace_id))
                if {"stay", "transport"} & scopes:
                    await self.adjust_connections(events, pool, routes, flights, locked_activities)
            if targeted:
                displaced = {event.item_id for event in old.events if event.kind == "activity"} if old else set()
                excluded = (reserved - displaced) if selective else set()
                target = change.target_id if change and change.scope == "activity" and batch == 0 else None
                if replace_id:
                    excluded.add(replace_id)
                if target and target in pool and target not in used:
                    excluded.discard(target)
                light = change and change.scope == "activity" and change.lighter and (change.day in (None, index + 1))
                cap = 1 if light or index in (0, req.days - 1) else 2
                if replace_id and old:
                    cap = max(cap, sum(event.kind == "activity" for event in old.events))
                await self.fill(req, day, events, pool, used, excluded, routes, flights, cap,
                                "activity" in economy, target)
                if old and target and target not in used and replace_id:
                    original = next((event for event in old.events if event.item_id == replace_id), None)
                    if original and replace_id in pool and replace_id not in used:
                        used.add(replace_id)
                        events.append(self.activity_event(pool[replace_id], original.start, original.end))
            events.sort(key=lambda event: localize(event.start))
            for first, second in zip(events, events[1:]):
                second.route_before = await routes.transfer(
                    first.arrival or first.place, second.place, transfer_buffer(first, second, flights))
            days.append(Day(date=day, events=events))

        activities = [pool[key] for key in dict.fromkeys(event.item_id for day in days for event in day.events
                                                       if event.kind == "activity")]
        # 第三步，费用按订单去重，市内交通按路段计费。
        costs = self.costs(req, days, legs, stay, activities, routes.now)
        total = sum(cost.quote.amount_minor or 0 for cost in costs if cost.quote.currency == "CNY")
        return Plan(days=days, legs=legs, stay=stay, activities=activities, costs=costs, total_minor=total,
                    budget_gap_minor=max(0, total - req.budget_yuan * 100),
                    cost_complete=(len(legs) == 2 and stay is not None and bool(activities)
                                   and all(cost.quote.amount_minor is not None and cost.quote.currency == "CNY"
                                           and cost.quote.status != "pending" for cost in costs)))

    @staticmethod
    def pick_leg(slot, pools, pins, prior, scopes, economy, now, mode, change, refresh, avoid) -> Leg | None:
        if slot in pins:
            return pins[slot].leg
        candidates = [leg for leg in pools.transport if leg.slot == slot and not expired(leg.quote.expires_at, now)
                      and (not mode or mode == leg.mode)]
        if prior and "transport" not in scopes:
            return prior
        if prior and refresh and "transport" not in economy and not change:
            renewed = next((leg for leg in candidates if leg.id == prior.id), None)
            if renewed:
                return renewed
        if change and change.scope == "transport" and change.target_id:
            target = next((leg for leg in candidates if leg.id == change.target_id), None)
            if target:
                return target
            if prior and not expired(prior.quote.expires_at, now):
                return prior
        if change and change.scope == "transport" and not change.cheaper and not change.mode and prior:
            other = [leg for leg in candidates if leg.id != prior.id]
            candidates = other or candidates
        candidates = [leg for leg in candidates if leg.id not in avoid] or candidates
        candidates.sort(key=lambda leg: (
            not (valid_local(leg.start) and valid_local(leg.end) and localize(leg.start) < localize(leg.end)),
            price(leg) if "transport" in economy else 0,
        ))
        return candidates[0] if candidates else None

    @staticmethod
    def pick_stay(pools, pins, prior, scopes, economy, now, change, refresh, avoid) -> Stay | None:
        if "stay" in pins:
            return pins["stay"].stay
        if prior and "stay" not in scopes:
            return prior
        candidates = [item for item in pools.stay if not expired(item.quote.expires_at, now)]
        if prior and refresh and "stay" not in economy and not change:
            renewed = next((stay for stay in candidates if stay.id == prior.id), None)
            if renewed:
                return renewed
        if change and change.scope == "stay":
            target = next((item for item in candidates if item.id == change.target_id), None)
            if target:
                return target
            if prior and not change.cheaper and not change.area and not change.clear_hotel_filters:
                other = [item for item in candidates if item.id != prior.id]
                candidates = other or candidates
        candidates = [item for item in candidates if item.id not in avoid] or candidates
        candidates.sort(key=lambda item: (not item.tax_included, price(item) if "stay" in economy else 0))
        return candidates[0] if candidates else None

    @staticmethod
    async def anchors(req, day, index, legs, stay, pins, routes) -> list[Event]:
        events = []
        for leg in legs:
            if index == (0 if leg.slot == "outbound" else req.days - 1):
                events.append(Event(id=leg.id, item_id=leg.id, kind=leg.slot, name=leg.name, start=leg.start,
                                    end=leg.end, place=leg.departure, arrival=leg.arrival, quote=leg.quote))
        if stay:
            # 首晚入住时间给到前序跨城交通。常规出发与返回酒店仅作为每日路线锚点。
            if index == 0:
                leg = next((leg for leg in legs if leg.slot == "outbound"), None)
                start = datetime.combine(day, stay.checkin_from, TZ)
                if leg:
                    buffer = 45 if leg.mode == "flight" else 20
                    transfer = await routes.transfer(leg.arrival, stay.place, buffer)
                    start = max(start, localize(leg.end) + timedelta(minutes=transfer.required_minutes if transfer else 0))
                events.append(Event(id="hotel-checkin", item_id=stay.id, kind="stay", name=f"入住 {stay.name}",
                                    start=start, end=start + timedelta(minutes=15), place=stay.place, quote=stay.quote,
                                    detail=f"{stay.place.area} · {stay.room_type} · {stay.rooms} 间房"))
            else:
                start = local(day, 8, 45)
                ends = start + timedelta(minutes=10) if index == req.days - 1 else start
                events.append(Event(id=f"hotel-start-{index + 1}", item_id=stay.id, kind="stay",
                                    name=f"{'退房' if index == req.days - 1 else '酒店出发'} · {stay.name}",
                                    start=start, end=ends, place=stay.place))
            if index != req.days - 1:
                end = local(day, 21)
                events.append(Event(id=f"hotel-end-{index + 1}", item_id=stay.id, kind="stay",
                                    name=f"返回酒店 · {stay.name}", start=end, end=end, place=stay.place))
        for pin in pins:
            if localize(pin.window.start).date() == day:
                events.append(ItineraryAgent.activity_event(pin.activity, pin.window.start, pin.window.end))
        return events

    @staticmethod
    def keep_activities(old: Day, pool: dict[str, Activity], used: set[str], exclude: str | None = None) -> list[Event]:
        preserved = []
        for event in old.events:
            if event.kind == "activity" and event.item_id != exclude and event.item_id in pool and event.item_id not in used:
                item = pool[event.item_id]
                preserved.append(ItineraryAgent.activity_event(item, event.start, event.end))
                used.add(item.id)
        return preserved

    @staticmethod
    async def adjust_connections(events, pool, routes, flights, locked_activities):
        # 酒店或班次发生变化时，优先在已有营业窗口内顺延活动，固定事件原样保留。
        events.sort(key=lambda event: localize(event.start))
        for first, second in zip(events, events[1:]):
            if second.kind != "activity" or second.item_id in locked_activities:
                continue
            item = pool[second.item_id]
            trip = await routes.transfer(first.arrival or first.place, second.place, transfer_buffer(first, second, flights))
            earliest = localize(first.end) + timedelta(minutes=trip.required_minutes if trip else 0)
            if earliest <= localize(second.start):
                continue
            end = earliest + (localize(second.end) - localize(second.start))
            if any(valid_local(window.start) and valid_local(window.end) and
                   window.start <= earliest < end <= window.end for window in item.windows):
                second.start, second.end = earliest, end

    @staticmethod
    def activity_event(item: Activity, start: datetime, end: datetime) -> Event:
        return Event(id=item.id, item_id=item.id, kind="activity", name=item.name, start=start, end=end,
                     place=item.place, quote=item.quote, detail=f"{item.detail} {item.reservation}")

    async def fill(self, req, day, events, pool, used, excluded, routes, flights, cap, economy, required):
        opens, closes = local(day, 9), local(day, 19, 30)
        for _ in range(max(0, cap - sum(event.kind == "activity" for event in events))):
            before_after = sorted(events, key=lambda e: localize(e.start))
            gaps = list(zip([None, *before_after], [*before_after, None]))
            best = None
            for first, second in gaps:
                # 去程前与返程后不安排目的地项目。
                if (first and first.kind == "return") or (second and second.kind == "outbound"):
                    continue
                free_start = max(opens, localize(first.end)) if first else opens
                free_end = min(closes, localize(second.start)) if second else closes
                if free_end - free_start < timedelta(minutes=45):
                    continue
                candidates = []
                for item in pool.values():
                    if item.id in used or item.id in excluded or (required and required not in used and item.id != required):
                        continue
                    for window in item.windows:
                        if not valid_local(window.start) or not valid_local(window.end):
                            continue
                        start = max(free_start, localize(window.start))
                        end_limit = min(free_end, localize(window.end))
                        if (end_limit - start).total_seconds() < item.minutes * 60:
                            continue
                        distance = (km_between(first.arrival or first.place, item.place) if first else 0)
                        distance += km_between(item.place, second.place) if second else 0
                        matches = len(set(req.interests).intersection(item.interests))
                        amount = min(2000, price(item) / 100 / req.travelers)
                        score = matches * 20 - distance * 2 - amount * (0.8 if economy else 0.015)
                        candidates.append((score, item, start, end_limit))
                # 按兴趣、距离和预算预排序，再用路线工具检查能否插入空档。
                for score, item, start, end_limit in sorted(candidates, key=lambda option: -option[0]):
                    if best and score <= best[0]:
                        break
                    probe = self.activity_event(item, start, start + timedelta(minutes=item.minutes))
                    if first:
                        trip = await routes.transfer(first.arrival or first.place, item.place,
                                                     transfer_buffer(first, probe, flights))
                        start = max(start, localize(first.end) + timedelta(minutes=trip.required_minutes if trip else 0))
                    end = start + timedelta(minutes=item.minutes)
                    if second:
                        trip = await routes.transfer(item.place, second.place, transfer_buffer(probe, second, flights))
                        end_limit = min(end_limit, localize(second.start) - timedelta(minutes=trip.required_minutes if trip else 0))
                    if end <= end_limit:
                        best = score, self.activity_event(item, start, end)
                        break
            if not best:
                break
            event = best[1]
            events.append(event)
            used.add(event.item_id)

    @staticmethod
    def costs(req, days, legs, stay, activities, now: datetime) -> list[Cost]:
        costs = [Cost(id=leg.id, category="transport", label=leg.name, quote=leg.quote) for leg in legs]
        if stay:
            costs.append(Cost(id=stay.id, category="stay", label=stay.name, quote=stay.quote))
        costs.extend(Cost(id=item.id, category="activity", label=item.name, quote=item.quote) for item in activities)
        for day in days:
            for event in day.events:
                transfer = event.route_before
                if transfer and transfer.route.km:
                    costs.append(Cost(id=f"route-{event.id}", category="route",
                                      label=f"{transfer.origin.name} → {transfer.destination.name}",
                                      quote=transfer.route.quote))
        costs.append(Cost(id="meals", category="meals", label="餐饮预留",
                          quote=Quote(source="行间 · 人均每日 ¥80", queried_at=now.astimezone(timezone.utc),
                                      amount_minor=req.travelers * req.days * 8000, status="estimated")))
        return costs
