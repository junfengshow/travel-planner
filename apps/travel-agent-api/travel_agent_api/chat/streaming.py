"""编排一次聊天回复。HTTPX 连接外部模型，Pydantic 校验工具参数，输出通过 SSE 发给前端。"""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing
from uuid import uuid4

import httpx
from pydantic import ValidationError

from ..agent_config.prompts import DEFAULT_PROMPTS, AgentPrompts
from ..execution.recorder import ExecutionRecorder
from ..llm.client import Message, ModelConfig, TokenUsage, function_tool, stream_model
from ..planning.agent import MAXIMUM_TURNS
from ..planning.catalog import CITIES, city_name, transport_for
from ..planning.itinerary import assemble
from ..planning.schemas import Itinerary, TripRequest, validate_dates
from .local import local_reply
from .schemas import ChatRequest, DestinationQuery, Submission

Event = tuple[str, dict]


# 用数据模型生成工具参数，保持模型看到的声明与服务端校验规则一致。
TOOLS = [
    function_tool(
        "lookup_destination",
        "查询指定城市的景点、换乘与美食。",
        DestinationQuery.model_json_schema(),
    ),
    function_tool(
        "lookup_transport",
        "参考该旅行需求对应的城际出行方式和交通枢纽。",
        TripRequest.model_json_schema(),
    ),
    function_tool(
        "submit_itinerary",
        "提交这次确认的旅行需求和行程。",
        Submission.model_json_schema(),
    ),
]


async def stream_chat(
    request: ChatRequest,
    config: ModelConfig | None,
    transport: httpx.AsyncBaseTransport | None,
    *,
    prompts: AgentPrompts = DEFAULT_PROMPTS,
    trace: ExecutionRecorder | None = None,
) -> AsyncIterator[str]:
    if trace is None:
        trace = ExecutionRecorder(request.session_id or uuid4(), request.messages[-1].content)
    try:
        # 先把文本和行程计入本轮记录。关闭聊天流时，aclosing 会关闭内部生成器并释放模型连接。
        async with aclosing(_reply(request, config, transport, prompts, trace)) as events:
            async for event, data in events:
                trace.observe(event, data)
                yield _sse(event, data)
    except (asyncio.CancelledError, GeneratorExit):
        trace.finish("cancelled")
        raise
    except Exception:
        trace.finish("failed")
        yield _sse(*_execution_event(trace))
        raise
    else:
        # 先保存最终记录，再推送给前端，最后才结束聊天流。
        trace.finish("completed")
        yield _sse(*_execution_event(trace))
        yield _sse("done", {})


async def _reply(
    request: ChatRequest,
    config: ModelConfig | None,
    transport: httpx.AsyncBaseTransport | None,
    prompts: AgentPrompts,
    trace: ExecutionRecorder,
) -> AsyncIterator[Event]:
    yield "status", {"message": "正在理解旅行需求"}
    yield _execution_event(trace)
    wrote_text = False
    if config:
        trace.run.source = "agent"
        try:
            async with (
                httpx.AsyncClient(timeout=55, transport=transport) as client,
                aclosing(_model_reply(request, config, client, prompts.chat, trace)) as events,
            ):
                async for event, data in events:
                    wrote_text = wrote_text or event == "delta"
                    yield event, data
        except (TimeoutError, httpx.HTTPError, ValueError):
            if wrote_text:
                yield "delta", {"text": "\n\n"}
        else:
            return

    # 未配置模型时直接走本地规划。模型超时、HTTP 请求失败或结果无效时，回退到同一条本地路径。
    trace.run.source = "fallback" if config else "local"
    with trace.step("local", "本地规划") as step:
        result = local_reply(request, model_unavailable=config is not None)
        step.output = (
            result.model_dump(mode="json", by_alias=True)
            if isinstance(result, Itinerary)
            else result
        )
    if isinstance(result, Itinerary):
        yield "delta", {"text": _introduction(result)}
        yield "plan", step.output
    else:
        note = "模型暂时不可用。\n" if config else ""
        yield "delta", {"text": note + result}


async def _model_reply(
    request: ChatRequest,
    config: ModelConfig,
    client: httpx.AsyncClient,
    instructions: str,
    trace: ExecutionRecorder,
) -> AsyncIterator[Event]:
    # 第一步，把提示词和会话历史交给模型，上一版行程作为后续修改的上下文。
    messages = [{"role": "system", "content": instructions}]
    for item in request.messages:
        content = item.content
        if item.role == "assistant" and item.itinerary:
            content += "\n上一版行程资料：" + item.itinerary.model_dump_json(by_alias=True)
        messages.append({"role": item.role, "content": content})

    wrote_text = False
    async with asyncio.timeout(70):
        for round_number in range(1, MAXIMUM_TURNS + 1):
            # 第二步，先推送模型步骤的运行状态，再转发新增文本并记录模型上报的 Token。
            answer = None
            with trace.step("model", config.model, round=round_number) as step:
                yield _execution_event(trace)
                model_output = {"text": "", "tool_calls": []}
                step.output = model_output
                async with aclosing(stream_model(client, config, messages, TOOLS)) as chunks:
                    async for output in chunks:
                        if isinstance(output, Message):
                            answer = output
                            model_output["tool_calls"] = [
                                {"id": call.id, "name": call.function.name}
                                for call in answer.tool_calls or []
                            ]
                        elif isinstance(output, TokenUsage):
                            step.usage = output
                        else:
                            model_output["text"] += output
                            wrote_text = True
                            yield "delta", {"text": output}

                if answer is None or (not answer.tool_calls and not (answer.content or "").strip()):
                    raise ValueError("模型未返回可用回复。")
            if not answer.tool_calls:
                return
            messages.append({"role": "assistant", **answer.model_dump(exclude_none=True)})

            # 第三步，模型完整返回工具参数后再执行。查询结果回填给下一轮，提交成功则发送完整行程。
            for call in answer.tool_calls:
                name = call.function.name
                if name == "lookup_destination":
                    yield "status", {"message": "正在查找景点和特色美食"}
                if name == "lookup_transport":
                    yield "status", {"message": "正在整理交通建议"}
                with trace.step(
                    "tool",
                    name,
                    round=round_number,
                    call_id=call.id,
                    arguments=_tool_arguments(call.function.arguments),
                ) as step:
                    result = _run_tool(name, call.function.arguments)
                    data = (
                        result.model_dump(mode="json", by_alias=True)
                        if isinstance(result, Itinerary)
                        else result
                    )
                    step.output = data
                    if isinstance(result, dict) and "error" in result:
                        step.error = result["error"]
                if isinstance(result, Itinerary):
                    if not wrote_text:
                        yield "delta", {"text": _introduction(result)}
                    yield "plan", data
                    return
                yield _execution_event(trace)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
            if answer.content:
                yield "delta", {"text": "\n\n"}
    raise ValueError("模型没有在调用次数内完成回复。")


def _tool_arguments(arguments: str):
    # 保留原始参数，便于在执行详情中查看模型提交的无效 JSON。
    try:
        return json.loads(arguments)
    except ValueError:
        return arguments


def _run_tool(name: str, arguments: str) -> Itinerary | list | dict:
    try:
        match name:
            case "lookup_destination":
                query = DestinationQuery.model_validate_json(arguments)
                return CITIES.get(city_name(query.destination), {}).get("routes", [])
            case "lookup_transport":
                trip = TripRequest.model_validate_json(arguments)
                return [leg.model_dump(by_alias=True) for leg in transport_for(trip)]
            case "submit_itinerary":
                submission = Submission.model_validate_json(arguments)
                validate_dates(submission.trip)
                return assemble(submission.trip, submission.itinerary, "agent")
            case _:
                return {"error": "工具不存在。"}
    except ValidationError as error:
        location = ".".join(map(str, error.errors()[0]["loc"])) or "工具参数"
        return {"error": f"请检查 {location} 的结构或取值。"}
    except ValueError as error:
        return {"error": str(error)}


def _introduction(plan: Itinerary) -> str:
    trip = plan.trip
    route = (
        f"在{trip.destination}" if not plan.transport else f"从{trip.origin}到{trip.destination}"
    )
    return f"我按{trip.travelers}人{route}游玩{trip.days}天来安排。下面是交通和每日行程。"


def _execution_event(trace: ExecutionRecorder) -> Event:
    return "execution", trace.run.model_dump(mode="json", by_alias=True)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
