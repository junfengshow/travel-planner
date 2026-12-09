"""用标准库 re 从中文对话提取条件，借助 Pydantic 校验后生成本地行程。"""

import re
from datetime import timedelta

from pydantic import ValidationError

from ..planning.catalog import CITIES, city_name, local_draft
from ..planning.itinerary import assemble
from ..planning.schemas import Itinerary, TripRequest, today, validate_dates
from .schemas import ChatRequest

PLACE = r"[\u4e00-\u9fffA-Za-z]{2,18}?"
NUMBER = r"\d+|[零一二两三四五六七八九十]+"
END_CITY = (
    rf"(?=出发|玩|旅游|旅行|自由行|一日游|游|\s*(?:{NUMBER})\s*(?:天|日)|[，。！？、,.!?\s]|$)"
)
FROM = re.compile(rf"从\s*({PLACE})\s*(?=出发|到|去|前往|[，。！、,\s]|$)")
DEPART = re.compile(rf"^({PLACE})\s*出发")
GO = re.compile(rf"(?:到|去|前往)\s*({PLACE}){END_CITY}")
DIRECT = re.compile(rf"^({PLACE})(?:到|去|前往)\s*({PLACE}){END_CITY}")
DAYS = re.compile(rf"(?<![第零一二两三四五六七八九十\d])({NUMBER})\s*(?:天|日游)")
DURATION_CHANGE = re.compile(rf"(增加|延长|减少|缩短|再加|再减|多|少)\s*({NUMBER})\s*天")
TRAVELERS = re.compile(rf"({NUMBER})\s*(?:个人|人|位)")
BUDGET = re.compile(
    r"(?:总预算|预算)[约是为：:\s]*(?:改成|改为|调整为|调到|加到|降到)?\s*"
    r"(?:人民币|¥|￥)?\s*(\d[\d,，]*(?:\.\d+)?)\s*([万千kK]?)"
)
INTEREST_TERMS = {
    "自然风光": r"风景|山水|自然风光|户外",
    "历史人文": r"历史|人文|博物馆|古迹",
    "地道美食": r"小吃|美食",
    "亲子出游": r"孩子|亲子|小孩",
    "轻松慢游": r"轻松|少走路|慢游|慢一点|老人",
}
PREFERENCE_TERMS = (
    r"高铁|动车|火车|飞机|航班|直飞|自驾|开车|大巴|客运|长途汽车",
    r"吃素|素食|不吃肉|不要肉|不辣|不吃辣|清淡|不要辣|海鲜|过敏",
    r"孩子|亲子|小孩|轻松|少走路|慢游|慢一点|老人",
)
CHINESE_NUMBERS = dict(zip("零一二三四五六七八九", range(10), strict=True)) | {"两": 2}


def _number(value: str) -> int:
    if value.isascii():
        return int(value)
    if "十" not in value:
        return CHINESE_NUMBERS.get(value, 0)
    high, _, low = value.partition("十")
    return 10 * CHINESE_NUMBERS.get(high, 1) + CHINESE_NUMBERS.get(low, 0)


def _locations(text: str, state: dict) -> None:
    # 先识别明确的起终点表达，再用当前对话状态判断同城出游或补填出发地。
    origin = FROM.search(text) or DEPART.search(text)
    direct_text = re.sub(
        r"^(?:我(?:们)?(?:想要|想|要|计划|打算|准备)|计划|打算|准备|想要|想|帮我)\s*", "", text
    )
    direct = DIRECT.search(direct_text) if not origin else None
    if direct:
        state["origin"], state["destination"] = direct.groups()
        return
    if origin:
        state["origin"] = origin[1]
    if (destination := GO.search(text)) and destination[1] not in {"哪里", "哪儿", "什么地方"}:
        state["destination"] = destination[1]
        return
    if state.get("destination") and re.fullmatch(r"(?:同城(?:出游)?|就在当地)[。！]?", text):
        state["origin"] = state["destination"]
        return
    if (
        not origin
        and state.get("destination")
        and not state.get("origin")
        and re.fullmatch(r"[\u4e00-\u9fff]{2,8}(?:市)?[。！]?", text)
        and not re.search(r"好的|可以|预算|轻松|同行|高铁|自驾|火车|飞机|不辣|吃素|不用|谢谢", text)
    ):
        state["origin"] = text.rstrip("。！")
        return
    for city in CITIES:
        if city in text and (not origin or city_name(origin[1]) != city):
            state["destination"] = city
            return


def _collect(text: str, state: dict) -> None:
    _locations(text, state)
    if change := DURATION_CHANGE.search(text):
        direction = -1 if change[1] in {"减少", "缩短", "再减", "少"} else 1
        state["days"] += direction * _number(change[2])
    elif days := DAYS.search(text):
        state["days"] = _number(days[1])
    if travelers := TRAVELERS.search(text):
        state["travelers"] = _number(travelers[1])
    if budget := BUDGET.search(text):
        units = {"万": 10000, "千": 1000, "k": 1000}
        amount = budget[1].replace(",", "").replace("，", "")
        state["budget"] = int(float(amount) * units.get(budget[2].lower(), 1))
    if re.search(r"去掉预算|预算不限|不设预算", text):
        state["budget"] = None
    if absolute := re.search(r"([0-9]{4})[-年]([0-9]{1,2})[-月]([0-9]{1,2})(?:日)?", text):
        state["start_date"] = "-".join((absolute[1], absolute[2].zfill(2), absolute[3].zfill(2)))
    elif relative := re.search(r"今天|明天|后天", text):
        state["start_date"] = today() + timedelta(
            days={"今天": 0, "明天": 1, "后天": 2}[relative[0]]
        )

    interests = state.get("interests", [])
    state["interests"] = list(
        dict.fromkeys(
            [
                *interests,
                *(name for name, pattern in INTEREST_TERMS.items() if re.search(pattern, text)),
            ]
        )
    )
    clauses = [part.strip() for part in re.split(r"[，。、,\n]", text) if part.strip()]
    previous = state.get("preferences", "").split("，")
    # 同类偏好以本轮补充为准，例如将高铁改为自驾时替换上次的交通偏好。
    for pattern in PREFERENCE_TERMS:
        updates = [part for part in clauses if re.search(pattern, part)]
        if updates:
            previous = [part for part in previous if not re.search(pattern, part)] + updates
    state["preferences"] = "，".join(dict.fromkeys(filter(None, previous)))[:600]


def local_reply(request: ChatRequest, model_unavailable: bool) -> str | Itinerary:
    state = {"days": 3, "travelers": 1}
    # 第一步，从最近一份已生成的行程恢复原有条件。
    first_new = 0
    previous_plan = None
    for index, message in enumerate(request.messages):
        if message.role == "assistant" and message.itinerary:
            previous_plan = message.itinerary
            state = previous_plan.trip.model_dump()
            first_new = index + 1
    # 第二步，只解析这之后的用户补充，再检查信息是否齐全、是否在本地覆盖范围内。
    try:
        for message in request.messages[first_new:]:
            if message.role == "user":
                _collect(message.content, state)

        origin, destination = state.get("origin"), state.get("destination")
        if not destination:
            return "你想去哪里玩？可以告诉我出发地和想去的城市，例如「从上海去杭州玩三天」。"
        if city_name(destination) not in CITIES:
            return "本地资料支持杭州、成都和西安。你可以选其中一座城市继续规划。"
        if not origin:
            return f"你准备从哪个城市出发去{destination}？如果已经在当地，告诉我同城出游就好。"
        if not 1 <= state["days"] <= 7:
            return "我可以安排 1–7 天的行程。你想玩几天？"
        trip = TripRequest.model_validate(state)
        validate_dates(trip)
    except (ValidationError, OverflowError):
        return "请检查出发日期、人数或预算。日期可以写成 YYYY-MM-DD，人数支持 1–20 人。"
    except ValueError as error:
        return str(error)

    # 第三步，条件未变时可以回答原行程的问题。条件有变化时重新生成完整行程。
    if previous_plan and trip == previous_plan.trip:
        question = request.messages[-1].content
        if day := re.search(rf"第({NUMBER})天(?:.*(?:什么|怎么|哪里|哪些))", question):
            number = _number(day[1])
            if 1 <= number <= len(previous_plan.days):
                entry = previous_plan.days[number - 1]
                stops = "、".join(
                    f"{activity.time} {activity.name}" for activity in entry.activities
                )
                return f"第 {number} 天在{entry.area}。安排是{stops}。\n{entry.getting_around}"
        return "我可以继续调整这份行程，比如「改成四天」、「预算改成 3000 元」或「改成自驾」。"

    draft = local_draft(trip)
    assert draft is not None
    note = "模型暂时不可用，本次行程依据本地旅行资料生成。" if model_unavailable else None
    return assemble(trip, draft, "local", note)
