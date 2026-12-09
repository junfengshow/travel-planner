"""校验模型或本地生成的草稿，并补齐日期、预算分配与出行提示。"""

from datetime import timedelta
from itertools import pairwise

from .catalog import city_name
from .schemas import Allocation, Day, Draft, Itinerary, Source, TripRequest


def assemble(
    trip: TripRequest, draft: Draft, source: Source, extra_notice: str | None = None
) -> Itinerary:
    # 第一步，检查城际交通和行程天数是否与用户需求一致。
    intercity = city_name(trip.origin) != city_name(trip.destination)
    directions = [leg.direction for leg in draft.transport]
    if intercity and directions != ["outbound", "return"]:
        raise ValueError("请依次提供去程和返程。")
    if not intercity and directions:
        raise ValueError("同城出游的城际交通应为空数组。")
    if len(draft.days) != trip.days:
        raise ValueError(f"请提供恰好 {trip.days} 天的行程。")

    # 第二步，逐日检查景点、美食和时间顺序，再计算日序和日期。
    days = []
    for number, day in enumerate(draft.days, start=1):
        if {activity.kind for activity in day.activities} != {"sight", "food"}:
            raise ValueError(f"第 {number} 天需同时安排景点和特色美食。")
        times = [activity.time for activity in day.activities]
        if any(before >= after for before, after in pairwise(times)):
            raise ValueError(f"第 {number} 天的游览时段需按时间递增。")
        travel_date = trip.start_date + timedelta(days=number - 1) if trip.start_date else None
        days.append(Day(**day.model_dump(), number=number, date=travel_date))

    # 第三步，汇总注意事项与预算分配，生成接口返回的完整行程。
    notices = [extra_notice] if extra_notice else []
    notices.extend(draft.notices)
    notices.append("出发前请查询实际班次、票价、营业时间和预约要求。")
    return Itinerary(
        trip=trip,
        source=source,
        transport=draft.transport,
        days=days,
        allocations=_allocate(trip, intercity),
        notices=notices,
    )


def _allocate(trip: TripRequest, intercity: bool) -> list[Allocation]:
    if trip.budget is None:
        return []
    # 异地行程的交通权重更高，超过一天时增加住宿项。
    weights = [("交通", 35 if intercity else 12), ("景区", 15), ("餐饮", 15)]
    if trip.days > 1:
        weights.insert(1, ("住宿", 35))
    total = sum(weight for _, weight in weights)
    assigned = cumulative = 0
    allocations = []
    # 按累计金额取整，分项相加始终等于填写的预算。
    for label, weight in weights:
        cumulative += weight
        rounded = (2 * trip.budget * cumulative + total) // (2 * total)
        allocations.append(Allocation(label=label, amount=rounded - assigned))
        assigned = rounded
    return allocations
