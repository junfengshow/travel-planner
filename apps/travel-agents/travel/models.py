from datetime import date as CalendarDate
from datetime import datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, HttpUrl

TZ = ZoneInfo("Asia/Shanghai")
Scope = Literal["transport", "stay", "activity", "route"]
Slot = Literal["outbound", "return", "stay", "activity"]
SourceStatus = Literal["live", "estimated", "pending", "demo", "confirmed"]
INTERESTS = ["自然风光", "历史人文", "地道美食", "博物馆", "茶文化", "休闲漫步"]


class Place(BaseModel):
    id: str
    name: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    area: str = ""


class Quote(BaseModel):
    source: str
    queried_at: datetime
    currency: str = Field(default="CNY", pattern=r"^[A-Z]{3}$")
    amount_minor: int | None = Field(default=None, ge=0)
    expires_at: datetime | None = None
    booking_url: HttpUrl | None = None
    status: SourceStatus


class Leg(BaseModel):
    id: str
    slot: Literal["outbound", "return"]
    name: str
    mode: Literal["flight", "train"]
    departure: Place
    arrival: Place
    start: datetime
    end: datetime
    quote: Quote


class Stay(BaseModel):
    id: str
    name: str
    place: Place
    room_type: str
    rooms: int = Field(ge=1)
    capacity: int = Field(ge=1)
    checkin: CalendarDate
    checkout: CalendarDate
    checkin_from: time = time(14)
    checkin_until: time = time(23)
    checkout_until: time = time(12)
    refundable: bool | None = None
    cancellation: str
    tax_included: bool
    quote: Quote


class Window(BaseModel):
    start: datetime
    end: datetime


class Activity(BaseModel):
    id: str
    name: str
    place: Place
    interests: list[str]
    detail: str
    windows: list[Window]
    minutes: int = Field(ge=1, le=720)
    effort: int = Field(ge=1, le=3)
    reservation: str
    quote: Quote


class Route(BaseModel):
    mode: str
    minutes: int = Field(ge=0)
    km: float = Field(ge=0)
    quote: Quote


class Pin(BaseModel):
    slot: Slot
    leg: Leg | None = None
    stay: Stay | None = None
    activity: Activity | None = None
    window: Window | None = None

    @property
    def id(self) -> str:
        item = self.leg or self.stay or self.activity
        assert item
        return item.id

    @property
    def scope(self) -> Scope:
        return {"outbound": "transport", "return": "transport", "stay": "stay", "activity": "activity"}[self.slot]


class BookedItem(BaseModel):
    slot: Slot
    name: str = Field(min_length=1, max_length=100)
    paid_minor: int | None = Field(default=None, ge=0)
    start: datetime | None = None
    end: datetime | None = None
    location_id: str | None = None
    mode: Literal["flight", "train"] | None = None


class TripInput(BaseModel):
    origin: str | None = None
    destination: str | None = None
    start_date: CalendarDate | None = None
    end_date: CalendarDate | None = None
    travelers: int | None = Field(default=None, ge=1, le=20)
    budget_yuan: int | None = Field(default=None, gt=0, le=1000000)
    interests: list[str] = Field(default_factory=list, max_length=12)
    hotel_area: str | None = None
    room_type: str | None = None
    hotel_max_night: int | None = Field(default=None, gt=0)
    hotel_max_km: float | None = Field(default=None, gt=0, le=100)
    refundable_only: bool = False
    booked: list[BookedItem] = Field(default_factory=list, max_length=25)
    simulate_timeout: Literal["transport", "stay", "activity", "route"] | None = None


class Requirements(BaseModel):
    origin: str
    destination: str
    start_date: CalendarDate
    end_date: CalendarDate
    travelers: int
    budget_yuan: int
    timezone: str = TZ.key
    interests: list[str]
    hotel_area: str | None = None
    room_type: str | None = None
    hotel_max_night: int | None = None
    hotel_max_km: float | None = None
    refundable_only: bool = False
    simulate_timeout: Scope | None = None

    @property
    def days(self) -> int:
        return (self.end_date - self.start_date).days + 1


class Intake(BaseModel):
    requirements: Requirements | None = None
    questions: dict[str, str] = Field(default_factory=dict)
    locks: list[Pin] = Field(default_factory=list)


class Pools(BaseModel):
    transport: list[Leg] = Field(default_factory=list)
    stay: list[Stay] = Field(default_factory=list)
    activity: list[Activity] = Field(default_factory=list)


class Notice(BaseModel):
    scope: Scope
    code: Literal["timeout", "unavailable", "route_fallback", "refresh_missing"]
    message: str
    item_ids: list[str] = Field(default_factory=list)


class Issue(BaseModel):
    code: str
    severity: Literal["hard", "warning"]
    reason: str
    date: CalendarDate | None = None
    item_ids: list[str] = Field(default_factory=list)
    rerun: list[Scope] = Field(default_factory=list)
    adjustable: list[str] = Field(default_factory=list)


class Transfer(BaseModel):
    origin: Place
    destination: Place
    route: Route
    buffer_minutes: int

    @property
    def required_minutes(self) -> int:
        return self.route.minutes + self.buffer_minutes


class Event(BaseModel):
    id: str
    item_id: str
    kind: Slot
    name: str
    start: datetime
    end: datetime
    place: Place
    arrival: Place | None = None
    quote: Quote | None = None
    detail: str = ""
    route_before: Transfer | None = None


class Day(BaseModel):
    date: CalendarDate
    events: list[Event]


class Cost(BaseModel):
    id: str
    category: Literal["transport", "stay", "activity", "route", "meals"]
    label: str
    quote: Quote


class Plan(BaseModel):
    days: list[Day]
    legs: list[Leg]
    stay: Stay | None
    activities: list[Activity]
    costs: list[Cost]
    total_minor: int
    budget_gap_minor: int
    cost_complete: bool
    issues: list[Issue] = Field(default_factory=list)
    notices: list[Notice] = Field(default_factory=list)
    status: Literal["ready", "partial", "conflict"] = "ready"


class Attempt(BaseModel):
    number: int
    stages: list[str]
    plan: Plan


class Change(BaseModel):
    kind: Literal["added", "removed", "schedule", "price", "details", "lock"]
    label: str
    before: str | None = None
    after: str | None = None


class Adjustment(BaseModel):
    scope: Literal["stay", "transport", "activity", "budget"]
    day: int | None = Field(default=None, ge=1, le=5)
    cheaper: bool = False
    area: str | None = None
    mode: Literal["train", "flight"] | None = None
    target_id: str | None = None
    replace_id: str | None = None
    lighter: bool = False
    budget_yuan: int | None = Field(default=None, gt=0, le=1000000)
    clear_hotel_filters: bool = False


class Version(BaseModel):
    trip_id: str
    number: int
    created_at: datetime
    reason: str
    requirements: Requirements
    locks: list[Pin]
    pools: Pools
    plan: Plan
    attempts: list[Attempt]
    changes: list[Change] = Field(default_factory=list)
    price_delta_minor: int | None = None
