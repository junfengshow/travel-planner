"""Pydantic 定义旅行需求、行程草稿和最终行程的字段类型、范围与别名。"""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Interest = Literal["自然风光", "历史人文", "地道美食", "亲子出游", "轻松慢游"]
Mode = Literal["rail", "flight", "car", "transit", "other"]
Source = Literal["agent", "local"]
Name = Annotated[str, StringConstraints(min_length=1, max_length=60)]
Detail = Annotated[str, StringConstraints(min_length=1, max_length=180)]
Notice = Annotated[str, StringConstraints(min_length=1, max_length=200)]
SHANGHAI = ZoneInfo("Asia/Shanghai")


# Python 可用下划线字段名构造模型，接口通过别名输出 startDate 等字段。
class Contract(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, populate_by_name=True)


class TripRequest(Contract):
    origin: Name
    destination: Name
    start_date: date | None = Field(default=None, alias="startDate")
    days: int = Field(strict=True, ge=1, le=7)
    travelers: int = Field(strict=True, ge=1, le=20)
    budget: int | None = Field(default=None, strict=True, ge=1, le=1_000_000)
    interests: list[Interest] = Field(default_factory=list, max_length=5)
    preferences: str = Field(default="", max_length=600)


class Transport(Contract):
    direction: Literal["outbound", "return"]
    mode: Mode
    departure: Annotated[str, StringConstraints(min_length=1, max_length=70)] = Field(alias="from")
    to: Annotated[str, StringConstraints(min_length=1, max_length=70)]
    note: Annotated[str, StringConstraints(min_length=1, max_length=220)]


class Activity(Contract):
    time: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    kind: Literal["sight", "food"]
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    area: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    detail: Detail


class DayDraft(Contract):
    title: Annotated[str, StringConstraints(min_length=1, max_length=45)]
    area: Name
    getting_around: Detail = Field(alias="gettingAround")
    activities: list[Activity] = Field(min_length=2, max_length=6)


class Draft(Contract):
    transport: list[Transport] = Field(max_length=2)
    days: list[DayDraft] = Field(min_length=1, max_length=7)
    notices: list[Notice] = Field(max_length=5)


class Day(DayDraft):
    number: int
    date: date | None


class Allocation(Contract):
    label: str
    amount: int


class Itinerary(Contract):
    trip: TripRequest
    source: Source
    transport: list[Transport]
    days: list[Day]
    allocations: list[Allocation]
    notices: list[Notice]


class Capabilities(Contract):
    model_enabled: bool = Field(alias="modelEnabled")
    local_destinations: list[str] = Field(alias="localDestinations")


def today() -> date:
    # 旅行日期统一按上海时区计算，在服务器使用其他时区时也保持一致。
    return datetime.now(SHANGHAI).date()


def validate_dates(trip: TripRequest) -> None:
    if trip.start_date is None:
        return
    if trip.start_date < today():
        raise ValueError("出发日期不能早于今天。")
    if trip.start_date > date.max - timedelta(days=trip.days - 1):
        raise ValueError("行程结束日期超出支持范围。")
