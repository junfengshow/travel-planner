from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from travel.models import Activity, Leg, Place, Requirements, Route, Stay


@dataclass(frozen=True)
class Search:
    requirements: Requirements
    now: datetime
    cheaper: bool = False
    ids: tuple[str, ...] = ()


class TransportProvider(Protocol):
    async def transport(self, query: Search, slots: tuple[str, ...], mode: str | None) -> list[Leg]: ...


class StayProvider(Protocol):
    async def stays(self, query: Search) -> list[Stay]: ...


class ActivityProvider(Protocol):
    async def activities(self, query: Search) -> list[Activity]: ...


class RouteProvider(Protocol):
    async def route(self, origin: Place, destination: Place, travelers: int, now: datetime) -> Route: ...


@dataclass(frozen=True)
class Providers:
    transport: TransportProvider
    stay: StayProvider
    activity: ActivityProvider
    route: RouteProvider
    modes: dict[str, Literal["demo", "http", "osrm"]]
    timeout: float = 4.0
