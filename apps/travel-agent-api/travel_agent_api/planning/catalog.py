"""从 cities.json 读取静态城市资料，并按偏好安排交通方式、景点和餐饮。"""

import json
import re
from pathlib import Path

from .schemas import Activity, DayDraft, Draft, Mode, Transport, TripRequest

# 每条路线将同一片区的景点、美食和换乘建议存放在一起。
CITIES = json.loads(Path(__file__).with_name("cities.json").read_text(encoding="utf-8"))
MODE_TERMS: dict[Mode, re.Pattern[str]] = {
    "rail": re.compile(r"高铁|动车|火车"),
    "flight": re.compile(r"飞机|航班|直飞"),
    "car": re.compile(r"自驾|开车"),
    "transit": re.compile(r"大巴|客运|长途汽车"),
}
NEGATIVE_MODE = re.compile(
    r"(?:不坐|不乘|不想坐|不要坐|不要|不考虑|不想|不)(飞机|航班|高铁|动车|火车|自驾|开车|大巴|客运|长途汽车)"
)
PLANT_BASED_MEALS = {
    "杭州": ("定胜糕与杭州素面", "到片区内的糕点铺或素食馆找定胜糕和清汤素面。"),
    "成都": ("清汤素面与红糖冰粉", "选清汤素面做正餐，搭配红糖冰粉。"),
    "西安": ("凉皮与甑糕", "搭配关中凉皮与糯米红枣甑糕，点单时确认调料。"),
}


def city_name(value: str) -> str:
    return value.removesuffix("市")


def transport_for(trip: TripRequest) -> list[Transport]:
    if city_name(trip.origin) == city_name(trip.destination):
        return []

    city = CITIES.get(city_name(trip.destination), {})
    # 先排除用户明确拒绝的方式，再在可选方式中优先满足用户偏好。
    excluded = "、".join(NEGATIVE_MODE.findall(trip.preferences))
    requested = NEGATIVE_MODE.sub("", trip.preferences)
    options = [name for name, term in MODE_TERMS.items() if not term.search(excluded)]
    mode = next(
        (name for name in options if MODE_TERMS[name].search(requested)),
        next(iter(options), "other"),
    )

    arrival = city.get({"rail": "hub", "flight": "airport"}.get(mode), trip.destination)
    is_nearby = city_name(trip.origin) in city.get("nearby", [])
    notes = {
        "rail": (
            "按出发日期查询直达高铁或动车。到站后按当天路线换乘市内交通。"
            if is_nearby
            else "按出发日期查询高铁，优先选直达或换乘较少的车次。到站后按当天路线换乘市内交通。",
            "按返程日期查询车次，从最后一站出发时给进站和安检留出时间。",
        ),
        "flight": (
            "按出发日期查询航班，确认实际抵达机场与航站楼，并预留进城时间。",
            "核对返程机场和航站楼，按航空公司要求预留值机和安检时间。",
        ),
        "car": (
            "出发前核对驾驶距离、限行和景区停车点，安排行车休息。",
            "离开前查看实时路况，绕开高峰并留出途中休息时间。",
        ),
        "transit": (
            "查询出发城市的客运站和线路，确认是否需要换乘。",
            "提前向客运站核对返程班次和上车点，留出换乘时间。",
        ),
        "other": (
            "请先确认可接受的城际交通方式，再安排行程。",
            "确定返程方式后，按实际出发时刻调整当天安排。",
        ),
    }[mode]
    return [
        Transport(
            direction="outbound", mode=mode, departure=trip.origin, to=arrival, note=notes[0]
        ),
        Transport(direction="return", mode=mode, departure=arrival, to=trip.origin, note=notes[1]),
    ]


def local_draft(trip: TripRequest) -> Draft | None:
    destination = city_name(trip.destination)
    city = CITIES.get(destination)
    if city is None:
        return None

    preferences = trip.preferences
    interests = set(trip.interests)
    slow = "轻松慢游" in interests or bool(re.search(r"少走路|慢一点|轻松|老人", preferences))
    if slow:
        interests.add("轻松慢游")
    if re.search(r"亲子|孩子|小孩", preferences):
        interests.add("亲子出游")
    # 每条片区路线按命中的兴趣标签数排序，匹配数相同的路线保留资料原有顺序。
    routes = sorted(
        city["routes"], key=lambda route: len(interests.intersection(route["tags"])), reverse=True
    )
    transport = transport_for(trip)
    days = []

    # 往返日按半天排，给行车或候机留出时间。
    for index, route in enumerate(routes[: trip.days]):
        on_arrival = bool(transport) and index == 0
        on_return = bool(transport) and index == trip.days - 1
        sight, second_sight = route["sights"]
        meal = _meal(destination, route["meal"], preferences)
        area = route["area"]
        activities = [
            Activity(
                time="14:00" if on_arrival else "09:30",
                kind="sight",
                name=sight[0],
                area=area,
                detail=sight[1],
            ),
            Activity(
                time="16:30" if on_arrival else "12:00",
                kind="food",
                name=meal[0],
                area=area,
                detail=meal[1],
            ),
        ]
        if not (on_arrival or on_return or slow):
            activities.append(
                Activity(
                    time="14:30",
                    kind="sight",
                    name=second_sight[0],
                    area=area,
                    detail=second_sight[1],
                )
            )
        days.append(
            DayDraft(
                title=route["title"],
                area=area,
                getting_around=route["gettingAround"],
                activities=activities,
            )
        )

    notices = []
    if transport:
        notices.append("逐日时段用于安排节奏，请根据实际去程抵达时间和返程出发时间调整。")
    if transport and trip.days == 1:
        notices.append("当天往返请先确认是否有足够的游览时间。")
    if preferences:
        notices.append("本地资料按兴趣、出行节奏、常见交通和饮食偏好关键词匹配。")
    return Draft(transport=transport, days=days, notices=notices)


def _meal(destination: str, meal: list[str], preferences: str) -> tuple[str, str]:
    vegetarian = re.search(r"素食|吃素|不吃肉|不要肉", preferences)
    avoid_seafood = re.search(r"不吃海鲜|海鲜过敏|虾蟹过敏|对虾过敏", preferences)
    # 条件 1，用户吃素，替换为素食候选。条件 2，用户避开海鲜且原菜含鱼虾时也替换。
    name, detail = (
        PLANT_BASED_MEALS[destination]
        if vegetarian or (avoid_seafood and re.search(r"虾|鱼", meal[0]))
        else meal
    )
    notes = [detail]
    if re.search(r"不吃辣|不要辣|清淡|不辣", preferences):
        notes.append("点单时确认是否可做清淡或无辣。")
    if vegetarian:
        notes.append("请店家确认汤底和调料符合你的素食要求。")
    if avoid_seafood:
        notes.append("请店家确认配料和共用厨具。")
    return name, " ".join(notes)
