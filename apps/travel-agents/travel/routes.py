import asyncio
from datetime import datetime

import httpx
from pydantic import ValidationError

from travel.logs.execution import safe_payload, trace_step
from travel.models import Notice, Place, Plan, Requirements, Route, Transfer
from travel.providers.contracts import Providers
from travel.providers.demo import estimate_route


def expired(expires_at: datetime | None, now: datetime) -> bool:
    return expires_at is not None and (expires_at.utcoffset() is None or expires_at <= now)


class RouteTool:
    def __init__(self, providers: Providers, req: Requirements, now: datetime, prior: Plan | None = None, refresh=False):
        self.providers = providers
        self.req = req
        self.now = now
        self.cache: dict[tuple, Route] = {}
        self.notice: Notice | None = None
        self.provider_failed = False
        if prior:
            for day in prior.days:
                for event in day.events:
                    leg = event.route_before
                    if leg and not expired(leg.route.quote.expires_at, now) and not (
                        refresh and leg.route.quote.source == "行间 · 直线距离估算"
                    ):
                        self.cache[self.key(leg.origin, leg.destination)] = leg.route

    @staticmethod
    def key(origin: Place, destination: Place) -> tuple:
        return origin.id, origin.lat, origin.lon, destination.id, destination.lat, destination.lon

    async def transfer(self, origin: Place, destination: Place, buffer: int) -> Transfer | None:
        if self.key(origin, origin) == self.key(origin, destination) and not buffer:
            return None
        key = self.key(origin, destination)
        if key not in self.cache:
            if origin.lat == destination.lat and origin.lon == destination.lon:
                self.cache[key] = estimate_route(origin, destination, self.req.travelers, self.now, demo=True)
            else:
                self.cache[key] = await self.lookup(origin, destination)
        route = self.cache[key]
        if route.quote.source == "行间 · 直线距离估算":
            self.notice = Notice(scope="route", code="route_fallback",
                                 message="路线供应商暂不可用，部分市内耗时和费用使用距离估算。")
        return Transfer(origin=origin, destination=destination, route=route, buffer_minutes=buffer)

    async def lookup(self, origin: Place, destination: Place) -> Route:
        with trace_step("tool", "route", {"provider": self.providers.modes["route"], "origin": origin,
                                           "destination": destination, "travelers": self.req.travelers}) as step:
            try:
                if self.provider_failed or self.req.simulate_timeout == "route":
                    raise TimeoutError
                result = await asyncio.wait_for(
                    self.providers.route.route(origin, destination, self.req.travelers, self.now),
                    timeout=self.providers.timeout,
                )
            except (TimeoutError, httpx.HTTPError, ValidationError, ValueError, KeyError, TypeError, IndexError) as error:
                result = estimate_route(origin, destination, self.req.travelers, self.now)
                if step is not None:
                    step.status = "fallback"
                    step.error = "供应商已跳过" if self.provider_failed else type(error).__name__
                self.provider_failed = True
            if step is not None:
                step.output = safe_payload(result)
            return result
