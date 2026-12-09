"""根据结构化旅行需求生成完整行程。模型调用使用 HTTPX，提交的行程草稿由 Pydantic 校验。"""

import asyncio
import json

import httpx
from pydantic import ValidationError

from ..agent_config.prompts import DEFAULT_PLANNING_PROMPT
from ..llm.client import ModelConfig, ask_model, function_tool
from .catalog import CITIES, city_name, local_draft, transport_for
from .itinerary import assemble
from .schemas import Draft, Itinerary, TripRequest

MAXIMUM_TURNS = 5
EMPTY_PARAMETERS = {"type": "object", "properties": {}, "additionalProperties": False}


TOOLS = [
    function_tool(
        "lookup_destination",
        "查询同片区的本地景点、市内交通与特色美食。可能没有覆盖。",
        EMPTY_PARAMETERS,
    ),
    function_tool(
        "lookup_transport", "查询本地城际出行建议与已知交通枢纽。只有静态参考。", EMPTY_PARAMETERS
    ),
    function_tool(
        "submit_itinerary",
        "提交中文旅行计划，包括去返程及按顺序排列的每日活动。",
        Draft.model_json_schema(),
    ),
]


class PlanningError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


async def plan_trip(
    trip: TripRequest,
    config: ModelConfig | None,
    transport: httpx.AsyncBaseTransport | None = None,
    *,
    instructions: str = DEFAULT_PLANNING_PROMPT,
) -> Itinerary:
    # 第一步，已配置模型时，先执行带超时限制的模型工具调用循环。
    if config:
        try:
            async with (
                asyncio.timeout(55),
                httpx.AsyncClient(timeout=55, transport=transport) as client,
            ):
                return await _run_model(trip, config, client, instructions)
        except (TimeoutError, httpx.HTTPError, ValueError):
            pass

    # 第二步，模型未配置或生成失败时，尝试从本地资料生成草稿，再做同样的行程校验。
    if draft := local_draft(trip):
        note = "模型暂时不可用，本次行程依据本地旅行资料生成。" if config else None
        return assemble(trip, draft, "local", note)
    if config:
        raise PlanningError(502, "模型未能生成行程。请稍后重试或更换目的地。")
    cities = "、".join(CITIES)
    raise PlanningError(422, f"本地资料覆盖{cities}。规划其他目的地需要配置旅行模型。")


async def _run_model(
    trip: TripRequest, config: ModelConfig, client: httpx.AsyncClient, instructions: str
) -> Itinerary:
    # 旅行需求已经由调用方确认，查询工具直接复用 trip，模型只需提交行程草稿。
    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": trip.model_dump_json(by_alias=True)},
    ]
    # 模型决定工具顺序。提交失败时先返还校验结果，再由模型决定如何修正。
    for _ in range(MAXIMUM_TURNS):
        message = await ask_model(client, config, messages, TOOLS)
        messages.append({"role": "assistant", **message.model_dump(exclude_none=True)})
        if not message.tool_calls:
            messages.append({"role": "user", "content": "请通过 submit_itinerary 提交结构化行程。"})

        for call in message.tool_calls or []:
            match call.function.name:
                case "lookup_destination":
                    result = CITIES.get(city_name(trip.destination), {}).get("routes", [])
                case "lookup_transport":
                    result = [leg.model_dump(by_alias=True) for leg in transport_for(trip)]
                case "submit_itinerary":
                    try:
                        return assemble(
                            trip, Draft.model_validate_json(call.function.arguments), "agent"
                        )
                    except ValidationError as error:
                        location = ".".join(map(str, error.errors()[0]["loc"])) or "根对象"
                        result = {"error": f"行程结构有误，请检查 {location}。"}
                    except ValueError as error:
                        result = {"error": str(error)}
                case _:
                    result = {"error": "工具不存在。"}
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
    raise ValueError("模型未在调用次数内提交有效行程。")
