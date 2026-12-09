"""用 pytest 和 AnyIO 运行异步聊天测试，通过 HTTPX MockTransport 模拟外部模型和分片响应。"""

import json
from uuid import uuid4

import anyio
import httpx
import pytest
from travel_agent_api.api import PREFIX, create_app
from travel_agent_api.chat.schemas import ChatRequest
from travel_agent_api.chat.streaming import stream_chat
from travel_agent_api.execution.recorder import ExecutionRecorder
from travel_agent_api.execution.store import ExecutionStore
from travel_agent_api.llm.client import model_config
from travel_agent_api.planning.catalog import local_draft
from travel_agent_api.planning.schemas import TripRequest

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _events(text):
    events = []
    for frame in text.strip().split("\n\n"):
        event, data = frame.split("\n", maxsplit=1)
        events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


async def test_chat_clarifies_and_revises_a_local_plan(tmp_path):
    app = create_app(environment={}, settings_path=tmp_path / "model.sqlite")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        url = f"{PREFIX}/chat"
        messages = [{"role": "user", "content": "我想去杭州玩三天，两个人。"}]
        first = await client.post(url, json={"messages": messages})
        assert first.headers["content-type"].startswith("text/event-stream")
        first_events = dict(_events(first.text))
        assert "从哪个城市" in first_events["delta"]["text"]
        assert "plan" not in first_events

        messages.extend(
            [
                {"role": "assistant", "content": first_events["delta"]["text"]},
                {"role": "user", "content": "上海出发，预算 2000 元，想坐高铁。"},
            ]
        )
        second = await client.post(url, json={"messages": messages})
        events = _events(second.text)
        assert [event for event, _ in events] == [
            "status",
            "execution",
            "delta",
            "plan",
            "execution",
            "done",
        ]
        assert events[1][1]["status"] == "running"
        assert events[-2][1]["status"] == "completed"
        plan = dict(events)["plan"]
        assert plan["trip"]["origin"] == "上海"
        assert plan["trip"]["destination"] == "杭州"
        assert plan["trip"]["days"] == 3
        assert plan["trip"]["travelers"] == 2
        assert plan["trip"]["budget"] == 2000

        messages.extend(
            [
                {
                    "role": "assistant",
                    "content": dict(events)["delta"]["text"],
                    "itinerary": plan,
                },
                {"role": "user", "content": "再加一天，预算改成 3500 元，改成自驾。"},
            ]
        )
        revised = dict(_events((await client.post(url, json={"messages": messages})).text))["plan"]
        assert revised["trip"]["days"] == 4
        assert revised["trip"]["budget"] == 3500
        assert all(leg["mode"] == "car" for leg in revised["transport"])


class DelayedFrames(httpx.AsyncByteStream):
    def __init__(self, pause):
        self.pause = pause
        self.closed = False

    async def __aiter__(self):
        first = _model_frame({"content": "正在查杭州的景点。"})
        # 刻意切开中文字符，确保上游分片边界不会损坏文字。
        split = first.index("杭".encode()) + 1
        yield first[:split]
        yield first[split:]
        await self.pause.wait()
        yield _model_frame(
            {
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "lookup",
                        "function": {
                            "name": "lookup_destination",
                            "arguments": '{"desti',
                        },
                    }
                ]
            }
        )
        yield _model_frame(
            {"tool_calls": [{"index": 0, "function": {"arguments": 'nation":"杭州"}'}}]}
        )
        yield _model_frame({}, "tool_calls")
        yield b"data: [DONE]\n\n"

    async def aclose(self):
        self.closed = True


def _model_frame(delta, finish_reason=None):
    body = {"choices": [{"delta": delta, "finish_reason": finish_reason}]}
    return f"data: {json.dumps(body, ensure_ascii=False)}\n\n".encode()


async def test_text_streams_before_tool_result_and_fragmented_arguments_are_assembled():
    pause = anyio.Event()
    trip = TripRequest(origin="上海", destination="杭州", days=3, travelers=2)
    draft = local_draft(trip)
    assert draft
    arguments = json.dumps(
        {
            "trip": trip.model_dump(mode="json", by_alias=True),
            "itinerary": draft.model_dump(mode="json", by_alias=True),
        },
        ensure_ascii=False,
    )

    def respond(request):
        body = json.loads(request.content)
        assert body["stream"] is True
        headers = {"Content-Type": "text/event-stream"}
        if body["messages"][-1]["role"] == "user":
            return httpx.Response(200, headers=headers, stream=DelayedFrames(pause))
        tool = body["messages"][-1]
        assert tool["tool_call_id"] == "lookup"
        assert json.loads(tool["content"])[0]["title"] == "西湖初见"
        reply = (
            _model_frame({"content": "已整理好这三天。"})
            + _model_frame(
                {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "submit",
                            "function": {
                                "name": "submit_itinerary",
                                "arguments": arguments,
                            },
                        }
                    ]
                }
            )
            + _model_frame({}, "tool_calls")
            + b"data: [DONE]\n\n"
        )
        return httpx.Response(200, headers=headers, content=reply)

    chat = ChatRequest.model_validate(
        {"messages": [{"role": "user", "content": "从上海去杭州三天"}]}
    )
    config = model_config({"DEEPSEEK_API_KEY": "mock-key"})
    output = stream_chat(chat, config, httpx.MockTransport(respond))
    with anyio.fail_after(2):
        assert dict(_events(await anext(output)))["status"]
        assert dict(_events(await anext(output)))["execution"]["steps"] == []
        [running_model] = dict(_events(await anext(output)))["execution"]["steps"]
        assert running_model["kind"] == "model" and running_model["status"] == "running"
        assert dict(_events(await anext(output)))["delta"]["text"] == "正在查杭州的景点。"
        pause.set()
        rest = _events("".join([frame async for frame in output]))
    assert ("delta", {"text": "已整理好这三天。"}) in rest
    assert dict(rest)["plan"]["source"] == "agent"
    snapshots = [data for event, data in rest if event == "execution"]
    assert snapshots[0]["steps"][-1]["output"][0]["title"] == "西湖初见"
    assert snapshots[-1]["status"] == "completed"
    assert rest[-1] == ("done", {})


async def test_closing_a_chat_releases_the_model_stream(tmp_path):
    source = DelayedFrames(anyio.Event())
    upstream = httpx.MockTransport(
        lambda _: httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=source)
    )
    session = uuid4()
    chat = ChatRequest.model_validate(
        {
            "session_id": session,
            "messages": [{"role": "user", "content": "从上海去杭州"}],
        }
    )
    store = ExecutionStore(tmp_path / "assistant.sqlite")
    trace = ExecutionRecorder(session, chat.messages[-1].content, store)
    output = stream_chat(
        chat, model_config({"DEEPSEEK_API_KEY": "mock-key"}), upstream, trace=trace
    )
    with anyio.fail_after(2):
        await anext(output)
        await anext(output)
        await anext(output)
        assert "正在查杭州" in await anext(output)
        assert store.list_session(session)[0].status == "running"
        await output.aclose()
    assert source.closed
    [summary] = store.list_session(session)
    trace = store.get(session, summary.id)
    assert trace
    assert trace.status == trace.steps[0].status == "cancelled"
    assert trace.output == trace.steps[0].output["text"] == "正在查杭州的景点。"
    assert trace.usage is None
