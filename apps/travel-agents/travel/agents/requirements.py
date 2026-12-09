from datetime import date, datetime, timezone

from travel.destinations import AIRPORT, ORIGINS, PLACES, STATION, valid_local
from travel.logs.execution import safe_payload, trace_step
from travel.models import Activity, BookedItem, Intake, Leg, Pin, Quote, Requirements, Stay, TripInput, TZ, Window

REQUIREMENT_QUESTIONS = {
    "origin": "从哪个城市出发？",
    "destination": "这次旅行去哪里？",
    "start_date": "哪一天出发？",
    "end_date": "哪一天返程？",
    "travelers": "有几位旅客？",
    "budget_yuan": "全员总预算是多少元？",
}


class RequirementsAgent:
    def run(self, draft: TripInput, today: date | None = None) -> Intake:
        with trace_step("agent", "requirements", round_number=0) as step:
            intake = self.normalize(draft, today)
            if step is not None:
                step.output = safe_payload(intake)
            return intake

    def normalize(self, draft: TripInput, today: date | None) -> Intake:
        today = today or datetime.now(TZ).date()
        questions = {key: prompt for key, prompt in REQUIREMENT_QUESTIONS.items() if not getattr(draft, key)}
        origin = (draft.origin or "").strip().removesuffix("市")
        destination = (draft.destination or "").strip().removesuffix("市")
        if draft.origin and origin not in ORIGINS:
            questions["origin"] = "请选择" + "、".join(ORIGINS) + "作为出发地。"
        if draft.destination and destination != "杭州":
            questions["destination"] = "第一版支持杭州，请确认目的地。"
        if draft.start_date and draft.start_date < today:
            questions["start_date"] = "出发日期须为今天或之后。"
        if draft.start_date and draft.end_date and not 2 <= (draft.end_date - draft.start_date).days <= 4:
            questions["end_date"] = "请选择含首尾共 3–5 天的旅行日期。"
        if questions:
            return Intake(questions=questions)

        values = draft.model_dump(exclude={"booked"})
        req = Requirements.model_validate(values | {"origin": origin, "destination": destination})
        locks = []
        for index, item in enumerate(draft.booked):
            try:
                locks.append(self.booked_pin(item, req, index))
            except ValueError as error:
                questions[f"booked.{index}"] = str(error)
        for slot in ("outbound", "return", "stay"):
            if sum(pin.slot == slot for pin in locks) > 1:
                questions["booked"] = "每个方向仅支持一个已订班次，住宿支持一间酒店或同一酒店的多间房。"
        return Intake(questions=questions) if questions else Intake(requirements=req, locks=locks)

    def booked_pin(self, item: BookedItem, req: Requirements, index: int) -> Pin:
        # 已订项目保留用户填写的成本。未提供金额时，留待检查阶段确认预算。
        key = f"booked-{index + 1}"
        quote = Quote(source="用户已订", queried_at=datetime.now(timezone.utc),
                      amount_minor=item.paid_minor, status="confirmed" if item.paid_minor is not None else "pending")
        if item.slot == "stay":
            if item.location_id not in PLACES:
                raise ValueError("已订酒店需要选择用于计算路线的所在位置。")
            if item.start is None or item.end is None:
                raise ValueError("请填写已订酒店的入住和退房日期。")
            if not valid_local(item.start) or not valid_local(item.end) or item.start.date() >= item.end.date():
                raise ValueError("请检查已订酒店的入住和退房日期及时区。")
            stay = Stay(id=key, name=item.name, place=PLACES[item.location_id], room_type="已订房型",
                        rooms=(req.travelers + 1) // 2, capacity=req.travelers, checkin=item.start.date(),
                        checkout=item.end.date(), cancellation="按原订单", tax_included=True, quote=quote)
            return Pin(slot="stay", stay=stay)
        if item.start is None or item.end is None:
            raise ValueError("请填写已订项目的开始和结束时间。")
        if not valid_local(item.start) or not valid_local(item.end) or item.start >= item.end:
            raise ValueError("请填写顺序正确且含 UTC+08:00 时区的开始和结束时间。")
        if item.slot in ("outbound", "return"):
            if not item.mode:
                raise ValueError("请确认已订跨城交通是航班还是高铁。")
            terminal = AIRPORT if item.mode == "flight" else STATION
            origin = ORIGINS[req.origin][0 if item.mode == "flight" else 1]
            departure, arrival = (origin, terminal) if item.slot == "outbound" else (terminal, origin)
            leg = Leg(id=key, slot=item.slot, name=item.name, mode=item.mode, departure=departure,
                      arrival=arrival, start=item.start, end=item.end, quote=quote)
            return Pin(slot=item.slot, leg=leg)
        if item.location_id not in PLACES:
            raise ValueError("已订活动需要选择用于计算路线的所在位置。")
        window = Window(start=item.start, end=item.end)
        minutes = int((item.end - item.start).total_seconds() // 60)
        if not 1 <= minutes <= 720:
            raise ValueError("单个已订活动须在 1 分钟到 12 小时之间。")
        activity = Activity(id=key, name=item.name, place=PLACES[item.location_id], interests=[],
                            windows=[window], minutes=minutes, effort=1, detail="按原订单",
                            reservation="已预约", quote=quote)
        return Pin(slot="activity", activity=activity, window=window)
