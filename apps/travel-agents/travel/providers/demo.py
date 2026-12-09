from datetime import datetime, timedelta
from math import asin, ceil, cos, radians, sin, sqrt

from travel.destinations import (
    AIRPORT, BAIDI, BOTANIC, CANAL, HEFANG, HUBIN, LAKE, LEIFENG, LINGYIN, LONGJING,
    MUSEUM, ORIGINS, PARK, STATION, WULIN, XIXI, local, place,
)
from travel.models import Activity, Leg, Place, Quote, Route, Stay, Window
from travel.providers.contracts import Search

HOTELS = [
    ("lakeside", "湖滨雅居", LAKE, 790, True, "双床 / 大床"),
    ("wulin", "武林里酒店", WULIN, 475, True, "双床 / 大床"),
    ("hefang", "清河坊客舍", HEFANG, 328, True, "双床 / 大床"),
    ("tea", "西湖茶隐民宿", MUSEUM, 570, False, "大床"),
    ("station", "城东轻住酒店", place("east-stay", "城东轻住酒店", 30.282, 120.202, "城东"), 309, False, "双床 / 大床"),
]
# 演示时段和价格均为固定样例，营业与预约规则由活动数据提供。
ACTIVITIES = [
    ("lakewalk", "湖滨观景步道", LAKE, ("自然风光", "休闲漫步"), 0, 55, 8, 21, 1, "沿湖散步，经过音乐喷泉广场。", "无需预约"),
    ("cruise", "西湖游船", LAKE, ("自然风光", "休闲漫步"), 70, 70, 9, 16, 1, "从湖滨出发，看湖心岛与远山。", "现场换票"),
    ("pagoda", "登雷峰塔", LEIFENG, ("历史人文", "自然风光"), 40, 65, 8, 17, 2, "登塔俯瞰西湖南岸。", "建议提前购票"),
    ("temple", "灵隐飞来峰造像", LINGYIN, ("历史人文", "自然风光"), 75, 110, 8, 17, 2, "石刻造像与古刹，步道有台阶。", "实名预约"),
    ("tea-tasting", "龙井村品茶", LONGJING, ("茶文化", "地道美食", "自然风光"), 118, 85, 10, 17, 1, "在茶园附近体验龙井茶。", "需提前预约"),
    ("tea-museum", "中国茶叶博物馆", MUSEUM, ("茶文化", "博物馆", "历史人文"), 0, 80, 9, 16, 1, "了解制茶工艺与茶器。", "实名预约"),
    ("wetland", "西溪湿地步道", XIXI, ("自然风光", "休闲漫步"), 80, 125, 8, 17, 3, "穿过水道、芦苇与湿地栈道。", "建议提前购票"),
    ("hefang-food", "清河坊小吃", HEFANG, ("地道美食", "历史人文"), 45, 70, 10, 21, 1, "在清河坊街巷安排一顿小吃。", "无需预约"),
    ("hefang-walk", "南宋御街散步", HEFANG, ("历史人文", "休闲漫步"), 0, 55, 9, 21, 1, "从鼓楼沿清河坊走一段。", "无需预约"),
    ("causeway", "白堤散步", BAIDI, ("自然风光", "休闲漫步"), 0, 70, 8, 20, 2, "从断桥沿白堤走到平湖秋月。", "无需预约"),
    ("canal", "大运河与拱宸桥", CANAL, ("历史人文", "休闲漫步"), 0, 80, 9, 20, 1, "沿运河走访桥西历史街区。", "无需预约"),
    ("botanic", "杭州植物园", BOTANIC, ("自然风光", "休闲漫步"), 10, 90, 8, 17, 2, "在植物园留一段林间散步时间。", "建议提前购票"),
    ("park", "柳浪闻莺", PARK, ("自然风光", "休闲漫步"), 0, 55, 8, 20, 1, "沿湖走到柳林与草坪。", "无需预约"),
    ("hubin-food", "湖滨杭帮菜", HUBIN, ("地道美食",), 105, 75, 11, 20, 1, "预留时间品尝杭帮菜。", "建议订座"),
    ("wulin", "武林路街区", WULIN, ("休闲漫步", "地道美食"), 0, 55, 10, 21, 1, "游逛小店与街区。", "无需预约"),
]


def km_between(origin: Place, destination: Place) -> float:
    lat1, lat2 = radians(origin.lat), radians(destination.lat)
    a = sin((lat2 - lat1) / 2)**2 + cos(lat1) * cos(lat2) * sin(radians(destination.lon - origin.lon) / 2)**2
    return 12742 * asin(sqrt(min(1, a)))


def sample_quote(now: datetime, yuan: int, url: str | None) -> Quote:
    return Quote(source="行间 · 杭州样例", queried_at=now, amount_minor=yuan * 100,
                 expires_at=now + timedelta(minutes=30), booking_url=url, status="demo")


class DemoProvider:
    async def transport(self, query: Search, slots: tuple[str, ...], mode: str | None) -> list[Leg]:
        req = query.requirements
        air, rail, flight_minutes, train_minutes = ORIGINS[req.origin]
        options = [
            ("flight", "直飞 · 经济舱", air, AIRPORT, flight_minutes, 1450, 8, 19),
            ("flight", "直飞 · 特惠经济舱", air, AIRPORT, flight_minutes, 990, 9, 20),
            ("train", "高铁 · 二等座", rail, STATION, train_minutes, 765, 7, 17),
            ("train", "高铁 · 特惠二等座", rail, STATION, train_minutes, 660, 8, 16),
        ]
        if req.origin == "上海":
            options = [(mode_, name, a, b, mins, 115 if i == 2 else 82, out, back)
                       for i, (mode_, name, a, b, mins, _, out, back) in enumerate(options) if mode_ == "train"]
        legs = []
        for index, (kind, name, origin, destination, minutes, yuan, out, back) in enumerate(options):
            if mode and mode != kind:
                continue
            for slot in slots:
                going = slot == "outbound"
                start = local(req.start_date, out) if going else local(req.end_date, back)
                # 长程高铁仍在当前旅行日内，返程提前发车。
                if not going and start + timedelta(minutes=minutes) >= local(req.end_date, 23, 59):
                    start = local(req.end_date, 11)
                departure, arrival = (origin, destination) if going else (destination, origin)
                amount = (yuan if going or kind == "train" else yuan - 70) * req.travelers
                url = "https://www.12306.cn/" if kind == "train" else "https://flights.ctrip.com/"
                legs.append(Leg(id=f"{slot}-{kind}-{index}", slot=slot, name=f"{name} · {'去程' if going else '返程'}",
                                mode=kind, departure=departure, arrival=arrival, start=start,
                                end=start + timedelta(minutes=minutes), quote=sample_quote(query.now, amount, url)))
        return legs

    async def stays(self, query: Search) -> list[Stay]:
        req = query.requirements
        rooms = (req.travelers + 1) // 2
        return [
            Stay(id=f"stay-{key}", name=name, place=location, room_type=req.room_type if req.room_type and req.room_type in room else room,
                 rooms=rooms, capacity=rooms * (2 if "双床" in room or "大床" in room else 1),
                 checkin=req.start_date, checkout=req.end_date, refundable=refundable,
                 cancellation="入住前一天可免费取消" if refundable else "确认后不可免费取消", tax_included=True,
                 quote=sample_quote(query.now, rate * (req.days - 1) * rooms, "https://hotels.ctrip.com/"))
            for key, name, location, rate, refundable, room in HOTELS
        ]

    async def activities(self, query: Search) -> list[Activity]:
        req = query.requirements
        options = []
        for key, name, location, tags, yuan, minutes, opens, closes, effort, detail, reservation in ACTIVITIES:
            days = [req.start_date + timedelta(days=i) for i in range(req.days)]
            windows = [Window(start=local(day, opens), end=local(day, closes))
                       for day in days if key != "tea-museum" or day.weekday() != 0]
            options.append(Activity(id=key, name=name, place=location, interests=list(tags), windows=windows,
                                    minutes=minutes, effort=effort, detail=detail, reservation=reservation,
                                    quote=sample_quote(query.now, yuan * req.travelers, "https://www.klook.com/zh-CN/"
                                                       if yuan else None)))
        return options

    async def route(self, origin: Place, destination: Place, travelers: int, now: datetime) -> Route:
        return estimate_route(origin, destination, travelers, now, demo=True)


def estimate_route(origin: Place, destination: Place, travelers: int, now: datetime, demo: bool = False) -> Route:
    distance = round(km_between(origin, destination) * 1.25, 1)
    walking = distance < 1.6
    minutes = ceil(distance * 14) if walking else ceil(9 + distance * 2)
    amount = 0 if walking else min(12, 3 + int(distance // 3)) * travelers * 100
    return Route(mode="步行" if walking else "市内公共交通", minutes=minutes, km=distance,
                 quote=Quote(source="行间 · 路线样例" if demo else "行间 · 直线距离估算", status="demo" if demo else "estimated",
                             queried_at=now, amount_minor=amount))
