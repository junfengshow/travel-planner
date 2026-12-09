import json

import httpx
import pytest
from travel_agent_api.api import PREFIX, create_app
from travel_agent_api.chat.streaming import TOOLS
from travel_agent_api.planning.catalog import local_draft
from travel_agent_api.planning.schemas import TripRequest


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_inspection_reads_live_tools_and_applies_saved_prompts(tmp_path):
    trip = TripRequest(origin="上海", destination="杭州", days=3, travelers=2)
    draft = local_draft(trip)
    assert draft
    seen = []

    def reply(request):
        body = json.loads(request.content)
        assert body["messages"][0]["role"] == "system"
        seen.append(body["messages"][0]["content"])
        if body.get("stream"):
            frame = {"choices": [{"delta": {"content": "收到了。"}, "finish_reason": "stop"}]}
            return httpx.Response(
                200,
                headers={"Content-Type": "text/event-stream"},
                text=f"data: {json.dumps(frame)}\n\ndata: [DONE]\n\n",
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "id": "submit",
                                    "type": "function",
                                    "function": {
                                        "name": "submit_itinerary",
                                        "arguments": draft.model_dump_json(by_alias=True),
                                    },
                                }
                            ]
                        }
                    }
                ]
            },
        )

    environment = {
        "TRAVEL_AGENT_MODEL_URL": "https://model.test/v1",
        "TRAVEL_AGENT_MODEL_NAME": "fixture",
    }
    path = tmp_path / "model.sqlite"
    model_transport = httpx.MockTransport(reply)
    app = create_app(environment, model_transport=model_transport, settings_path=path)
    endpoint = f"{PREFIX}/agent"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(endpoint)
        assert response.status_code == 200
        info = response.json()
        assert info["model"] == "fixture"
        assert info["local_destinations"] == ["杭州", "成都", "西安"]
        assert [(tool["id"], tool["parameters"]) for tool in info["tools"]] == [
            (tool["function"]["name"], tool["function"]["parameters"]) for tool in TOOLS
        ]
        prompts = {prompt["id"]: prompt for prompt in info["prompts"]}
        assert not prompts["planning"]["customized"]
        assert (
            await client.put(f"{endpoint}/prompts/conversation", json={"content": "  "})
        ).status_code == 422
        for name, content in {
            "planning": "测试规划指令。",
            "conversation": "测试对话指令。",
        }.items():
            saved = await client.put(f"{endpoint}/prompts/{name}", json={"content": content})
            assert saved.status_code == 200
            assert saved.json()["customized"]

        chat = await client.post(
            f"{PREFIX}/chat", json={"messages": [{"role": "user", "content": "从上海去杭州"}]}
        )
        assert "event: done" in chat.text
        assert seen[-1] == "测试规划指令。\n测试对话指令。"
        itinerary = await client.post(
            f"{PREFIX}/itinerary", json=trip.model_dump(mode="json", by_alias=True)
        )
        assert itinerary.json()["source"] == "agent"
        assert seen[-1] == "测试规划指令。"

    restarted = create_app(environment, model_transport=model_transport, settings_path=path)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=restarted), base_url="http://test"
    ) as client:
        prompts = {
            prompt["id"]: prompt for prompt in (await client.get(endpoint)).json()["prompts"]
        }
        assert prompts["conversation"]["content"] == "测试对话指令。"
        reset = await client.put(
            f"{endpoint}/prompts/planning", json={"content": prompts["planning"]["default_content"]}
        )
        assert reset.json()["customized"] is False
        prompts = {
            prompt["id"]: prompt for prompt in (await client.get(endpoint)).json()["prompts"]
        }
        assert prompts["conversation"]["customized"]
