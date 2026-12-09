from travel.agents.check import money
from travel.models import Change, Plan, TZ


def event_time(event) -> str:
    return f"{event.start.astimezone(TZ):%m/%d %H:%M}–{event.end.astimezone(TZ):%H:%M} · {event.place.name}"


def quoted_amount(cost):
    if cost is None or cost.quote.amount_minor is None:
        return None
    quote = cost.quote
    return money(quote.amount_minor) if quote.currency == "CNY" else f"{quote.currency} {quote.amount_minor / 100:.2f}"


def changes_between(before: Plan, after: Plan) -> list[Change]:
    old = {event.id: event for day in before.days for event in day.events}
    new = {event.id: event for day in after.days for event in day.events}
    changes = []
    for key in dict.fromkeys([*old, *new]):
        first, second = old.get(key), new.get(key)
        if first is None:
            changes.append(Change(kind="added", label=second.name, after=event_time(second)))
        elif second is None:
            changes.append(Change(kind="removed", label=first.name, before=event_time(first)))
        elif first.item_id != second.item_id or first.name != second.name:
            changes.append(Change(kind="details", label=f"{first.name} → {second.name}",
                                  before=event_time(first), after=event_time(second)))
        elif (first.start, first.end, first.place) != (second.start, second.end, second.place):
            changes.append(Change(kind="schedule", label=second.name, before=event_time(first), after=event_time(second)))
        if first and second and first.route_before and second.route_before:
            old_route, new_route = first.route_before, second.route_before
            if (old_route.required_minutes, old_route.origin.id, old_route.destination.id, old_route.route.mode) != (
                new_route.required_minutes, new_route.origin.id, new_route.destination.id, new_route.route.mode
            ):
                changes.append(Change(kind="schedule", label=f"前往 {second.place.name}",
                                      before=f"{old_route.origin.name} · {old_route.required_minutes} 分钟",
                                      after=f"{new_route.origin.name} · {new_route.required_minutes} 分钟"))
    old_costs = {cost.id: cost for cost in before.costs}
    new_costs = {cost.id: cost for cost in after.costs}
    for key in dict.fromkeys([*old_costs, *new_costs]):
        first, second = old_costs.get(key), new_costs.get(key)
        amount_before, amount_after = quoted_amount(first), quoted_amount(second)
        if amount_before != amount_after:
            changes.append(Change(kind="price", label=(second or first).label, before=amount_before, after=amount_after))
    return changes
