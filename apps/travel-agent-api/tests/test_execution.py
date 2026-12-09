import json
from uuid import uuid4

import httpx
import pytest
from travel_agent_api.api import PREFIX, create_app
from travel_agent_api.execution.recorder import ExecutionRecorder
from travel_agent_api.execution.store import ExecutionStore

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_local_runs_are_persisted_and_scoped_to_the_session(tmp_path):
    path = tmp_path / "assistant.sqlite"
    session, other = str(uuid4()), str(uuid4())
    body = {
        "session_id": session,
        "messages": [{"role": "user", "content": "从上海去杭州玩三天。"}],
    }
    async with client_for(create_app(environment={}, settings_path=path)) as client:
        reply = await client.post(f"{PREFIX}/chat", json=body)
        assert reply.headers["x-travel-session-id"] == session
        assert "event: plan" in reply.text
        final_execution = json.loads(
            reply.text.rsplit("event: execution\ndata: ", 1)[1].split("\n\n")[0]
        )

    async with client_for(create_app(environment={}, settings_path=path)) as client:
        runs = (await client.get(f"{PREFIX}/sessions/{session}/runs")).json()
        assert len(runs) == 1
        summary = runs[0]
        assert "steps" not in summary and "input" not in summary and "output" not in summary
        assert summary["session_id"] == session
        assert summary["status"] == "completed"
        assert summary["source"] == "local"
        assert summary["model_calls"] == 0 and summary["usage"] is None
        assert (await client.get(f"{PREFIX}/sessions/{other}/runs")).json() == []
        run_id = summary["id"]
        assert (await client.get(f"{PREFIX}/sessions/{other}/runs/{run_id}")).status_code == 404
        detail = (await client.get(f"{PREFIX}/sessions/{session}/runs/{run_id}")).json()
        assert detail == final_execution
        assert detail["input"] == body["messages"][-1]["content"]
        assert detail["duration_ms"] >= 0
        assert "下面是交通和每日行程" in detail["output"]
        assert detail["itinerary"]["trip"]["destination"] == "杭州"
        assert detail["steps"][0]["kind"] == "local"


async def test_delete_session_removes_only_its_runs_and_blocks_late_writes(tmp_path):
    path = tmp_path / "assistant.sqlite"
    app = create_app(environment={}, settings_path=path)
    session, other = uuid4(), uuid4()
    store = ExecutionStore(path)
    pending = ExecutionRecorder(session, "从上海去杭州", store)
    body = {"messages": [{"role": "user", "content": "从郑州去西安玩三天。"}]}
    async with client_for(app) as client:
        assert (
            await client.post(f"{PREFIX}/chat", json={**body, "session_id": str(other)})
        ).status_code == 200
        endpoint = f"{PREFIX}/sessions/{session}"
        assert (await client.get(f"{endpoint}/runs/{pending.run.id}")).status_code == 200
        assert (await client.delete(endpoint)).status_code == 204

        with pending.step("local", "本地规划") as step:
            step.output = "删除前启动的回复。"
        pending.finish("completed")
        assert (await client.get(f"{endpoint}/runs")).json() == []
        assert (await client.get(f"{endpoint}/runs/{pending.run.id}")).status_code == 404
        assert len((await client.get(f"{PREFIX}/sessions/{other}/runs")).json()) == 1
        assert (await client.delete(endpoint)).status_code == 204

        stale = await client.post(f"{PREFIX}/chat", json={**body, "session_id": str(session)})
        assert stale.status_code == 410
        assert (await client.get(f"{endpoint}/runs")).json() == []


def sse_response(*frames):
    data = "".join(f"data: {json.dumps(frame, ensure_ascii=False)}\n\n" for frame in frames)
    return httpx.Response(
        200,
        headers={"Content-Type": "text/event-stream"},
        text=data + "data: [DONE]\n\n",
    )


async def test_model_turns_capture_tool_parameters_results_and_provider_usage(tmp_path):
    session = str(uuid4())
    calls = []

    def model_reply(request):
        body = json.loads(request.content)
        assert body["stream_options"] == {"include_usage": True}
        calls.append(body)
        if len(calls) == 1:
            delta = {
                "content": "先查一下景点。",
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "call-1",
                        "function": {
                            "name": "lookup_destination",
                            "arguments": '{"destination":"杭州"}',
                        },
                    }
                ],
            }
            return sse_response(
                {"choices": [{"delta": delta, "finish_reason": "tool_calls"}]},
                {
                    "choices": [],
                    "usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 3,
                        "total_tokens": 13,
                    },
                },
            )
        assert body["messages"][-1]["tool_call_id"] == "call-1"
        return sse_response(
            {
                "choices": [
                    {
                        "delta": {"content": "可以从西湖湖滨开始。"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 35,
                    "completion_tokens": 7,
                    "total_tokens": 42,
                },
            }
        )

    app = create_app(
        {
            "TRAVEL_AGENT_MODEL_URL": "https://model.test/v1",
            "TRAVEL_AGENT_MODEL_NAME": "fixture",
        },
        model_transport=httpx.MockTransport(model_reply),
        settings_path=tmp_path / "assistant.sqlite",
    )
    async with client_for(app) as client:
        response = await client.post(
            f"{PREFIX}/chat",
            json={
                "session_id": session,
                "messages": [{"role": "user", "content": "杭州有什么景点？"}],
            },
        )
        assert "event: done" in response.text
        endpoint = f"{PREFIX}/sessions/{session}/runs"
        [summary] = (await client.get(endpoint)).json()
        assert summary["usage"] == {
            "prompt_tokens": 45,
            "completion_tokens": 10,
            "total_tokens": 55,
        }
        assert summary["reported_calls"] == summary["model_calls"] == 2
        run = (await client.get(f"{endpoint}/{summary['id']}")).json()
    first, tool, last = run["steps"]
    assert [step["kind"] for step in (first, tool, last)] == ["model", "tool", "model"]
    assert all(step["duration_ms"] >= 0 and step["status"] == "completed" for step in run["steps"])
    assert first["usage"]["total_tokens"] == 13
    assert first["output"]["tool_calls"] == [{"id": "call-1", "name": "lookup_destination"}]
    assert tool["arguments"] == {"destination": "杭州"}
    assert tool["output"][0]["title"] == "西湖初见"
    assert last["output"]["text"] == "可以从西湖湖滨开始。"
    assert run["output"] == "先查一下景点。\n\n可以从西湖湖滨开始。"


async def test_unsupported_usage_options_keep_the_stream_available(tmp_path):
    def model_reply(request):
        if json.loads(request.content).get("stream_options"):
            return httpx.Response(400, json={"error": {"message": "unsupported stream_options"}})
        return sse_response(
            {
                "choices": [{"delta": {"content": "你想去哪里？"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": "unknown"},
            }
        )

    app = create_app(
        {
            "TRAVEL_AGENT_MODEL_URL": "https://model.test/v1",
            "TRAVEL_AGENT_MODEL_NAME": "fixture",
        },
        model_transport=httpx.MockTransport(model_reply),
        settings_path=tmp_path / "assistant.sqlite",
    )
    async with client_for(app) as client:
        response = await client.post(
            f"{PREFIX}/chat",
            json={
                "messages": [{"role": "user", "content": "我想旅行。"}],
            },
        )
        assert "你想去哪里" in response.text
        session = response.headers["x-travel-session-id"]
        [summary] = (await client.get(f"{PREFIX}/sessions/{session}/runs")).json()
        assert summary["source"] == "agent"
        assert summary["model_calls"] == 1 and summary["reported_calls"] == 0
        assert summary["usage"] is None
