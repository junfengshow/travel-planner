import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

import httpx
from pydantic import ValidationError

from travel.destinations import LAKE
from travel.logs.execution import safe_payload, trace_step
from travel.models import Activity, Leg, Notice, Scope, Stay
from travel.providers.contracts import Providers, Search
from travel.providers.demo import km_between

T = TypeVar("T")


@dataclass
class SearchResult(Generic[T]):
    items: list[T] = field(default_factory=list)
    notice: Notice | None = None


def price(item: Leg | Stay | Activity) -> float:
    quote = item.quote
    return quote.amount_minor if quote.currency == "CNY" and quote.amount_minor is not None else float("inf")


async def run_provider(scope: Scope, request: Awaitable[list[T]], providers: Providers,
                       query: Search, **filters) -> SearchResult[T]:
    name = {"transport": "跨城交通", "stay": "住宿", "activity": "活动"}[scope]
    simulated = query.requirements.simulate_timeout == scope
    with trace_step("tool", scope, {"provider": providers.modes[scope], "query": query, **filters}) as step:
        # 搜索失败返回可追踪的结果，其他并行节点继续交付候选。
        try:
            items = await asyncio.wait_for(request, timeout=0 if simulated else providers.timeout)
        except (TimeoutError, httpx.TimeoutException):
            notice = Notice(scope=scope, code="timeout", message=f"{name}供应商响应超时，已保留其他结果。")
        except (httpx.HTTPError, ValidationError, ValueError, KeyError, TypeError, IndexError):
            notice = Notice(scope=scope, code="unavailable", message=f"{name}供应商返回异常，已保留其他结果。")
        else:
            if step is not None:
                step.output = safe_payload({"items": items})
            return SearchResult(items=items)

        if step is not None:
            step.status = "timeout" if notice.code == "timeout" else "error"
            step.output = safe_payload(notice)
        return SearchResult(notice=notice)


class TransportAgent:
    def __init__(self, providers: Providers):
        self.providers = providers

    async def run(self, query: Search, slots: tuple[str, ...], mode: str | None) -> SearchResult[Leg]:
        result = await run_provider("transport", self.providers.transport.transport(query, slots, mode),
                                    self.providers, query, slots=slots, mode=mode)
        result.items = [leg for leg in result.items
                        if (leg.slot in slots and (not mode or leg.mode == mode)) or leg.id in query.ids]
        if query.cheaper:
            result.items.sort(key=price)
        return result


class StayAgent:
    def __init__(self, providers: Providers):
        self.providers = providers

    async def run(self, query: Search) -> SearchResult[Stay]:
        req = query.requirements
        result = await run_provider("stay", self.providers.stay.stays(query), self.providers, query)
        result.items = [stay for stay in result.items if stay.id in query.ids or (
            stay.checkin <= req.start_date and stay.checkout >= req.end_date
            and stay.capacity >= req.travelers
            and (not req.hotel_area or req.hotel_area in stay.place.area)
            and (not req.room_type or req.room_type in stay.room_type)
            and (not req.refundable_only or stay.refundable is True)
            and (not req.hotel_max_km or km_between(LAKE, stay.place) <= req.hotel_max_km)
            and (not req.hotel_max_night or price(stay) <= req.hotel_max_night * 100 * (req.days - 1))
        )]
        if query.cheaper:
            result.items.sort(key=price)
        return result


class ActivityAgent:
    def __init__(self, providers: Providers):
        self.providers = providers

    async def run(self, query: Search) -> SearchResult[Activity]:
        result = await run_provider("activity", self.providers.activity.activities(query), self.providers, query)
        result.items = [item for item in result.items if item.windows or item.id in query.ids]
        return result
