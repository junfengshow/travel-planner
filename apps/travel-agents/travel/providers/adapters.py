import os
from datetime import datetime
from math import ceil

import httpx
from pydantic import TypeAdapter

from travel.models import Activity, Leg, Place, Quote, Route, Stay
from travel.providers.contracts import Providers, Search
from travel.providers.demo import DemoProvider


class HTTPProvider:
    """网关将供应商原始字段映射为标准模型。适配器校验响应并保留供应商元数据。"""

    def __init__(self, url: str, token: str | None):
        self.url = url
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    async def post(self, payload: dict) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.post(self.url, json=payload, headers=self.headers)
            response.raise_for_status()
            return response.json()

    async def search(self, query: Search, scope: str, **filters) -> list:
        result = await self.post({
            "type": scope, "requirements": query.requirements.model_dump(mode="json", exclude={"simulate_timeout"}),
            "cheaper": query.cheaper, "ids": query.ids, **filters,
        })
        return result["items"]

    async def transport(self, query: Search, slots: tuple[str, ...], mode: str | None) -> list[Leg]:
        return TypeAdapter(list[Leg]).validate_python(await self.search(query, "transport", slots=slots, mode=mode))

    async def stays(self, query: Search) -> list[Stay]:
        return TypeAdapter(list[Stay]).validate_python(await self.search(query, "stay"))

    async def activities(self, query: Search) -> list[Activity]:
        return TypeAdapter(list[Activity]).validate_python(await self.search(query, "activity"))

    async def route(self, origin: Place, destination: Place, travelers: int, now: datetime) -> Route:
        result = await self.post({"type": "route", "origin": origin.model_dump(mode="json"),
                                  "destination": destination.model_dump(mode="json"), "travelers": travelers})
        return Route.model_validate(result)


class OSRMProvider:
    def __init__(self, url: str):
        self.url = url.rstrip("/")

    async def route(self, origin: Place, destination: Place, travelers: int, now: datetime) -> Route:
        points = f"{origin.lon},{origin.lat};{destination.lon},{destination.lat}"
        async with httpx.AsyncClient(headers={"User-Agent": "Xingjian-Travel-Planner/0.1 (OSRM client)"}) as client:
            response = await client.get(f"{self.url}/route/v1/driving/{points}", params={"overview": "false"})
            response.raise_for_status()
        raw = response.json()["routes"][0]
        km = round(raw["distance"] / 1000, 1)
        return Route(mode="驾车", minutes=max(1, ceil(raw["duration"] / 60)), km=km,
                     quote=Quote(source="OSRM / OpenStreetMap（车费估算）", status="estimated", queried_at=now,
                                 amount_minor=ceil(10 + 2 * km) * ceil(travelers / 4) * 100))


def configured_providers() -> Providers:
    demo = DemoProvider()
    adapters, modes = {}, {}
    for scope in ("transport", "stay", "activity", "route"):
        prefix = f"TRAVEL_{scope.upper()}"
        url = os.getenv(f"{prefix}_URL")
        adapters[scope] = HTTPProvider(url, os.getenv(f"{prefix}_TOKEN")) if url else demo
        modes[scope] = "http" if url else "demo"
    if osrm_url := os.getenv("TRAVEL_OSRM_URL"):
        if modes["route"] == "demo":
            adapters["route"], modes["route"] = OSRMProvider(osrm_url), "osrm"
    return Providers(**adapters, modes=modes, timeout=float(os.getenv("TRAVEL_PROVIDER_TIMEOUT", "4")))
