"""pytest 运行接口测试，HTTPX ASGITransport 在测试进程里直接调用 FastAPI。"""

import json
from datetime import date, datetime

import httpx
import pytest
from travel_agent_api.api import PREFIX, create_app
from travel_agent_api.planning.schemas import SHANGHAI

pytestmark = pytest.mark.anyio
TRIP = {"origin": "上海", "destination": "杭州", "days": 3, "travelers": 2, "budget": 3001}
START_DATE = date(datetime.now(SHANGHAI).year + 1, 12, 31)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def api_client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


@pytest.mark.parametrize("destination", ["杭州", "成都", "西安"])
async def test_local_itinerary_preserves_web_contract(destination, tmp_path):
    async with api_client(
        create_app(environment={}, settings_path=tmp_path / "model.sqlite")
    ) as client:
        capabilities = (await client.get(f"{PREFIX}/capabilities")).json()
        response = await client.post(
            f"{PREFIX}/itinerary",
            json={
                **TRIP,
                "destination": destination,
                "startDate": START_DATE.isoformat(),
                "days": 7,
            },
        )
    assert capabilities == {"modelEnabled": False, "localDestinations": ["杭州", "成都", "西安"]}
    assert response.status_code == 200
    plan = response.json()
    assert plan["source"] == "local"
    assert plan["trip"]["startDate"] == START_DATE.isoformat()
    assert [leg["direction"] for leg in plan["transport"]] == ["outbound", "return"]
    assert plan["transport"][0]["from"] == "上海"
    assert len(plan["days"]) == 7
    assert plan["days"][1]["date"] == date(START_DATE.year + 1, 1, 1).isoformat()
    assert sum(row["amount"] for row in plan["allocations"]) == 3001
    for day in plan["days"]:
        assert day["gettingAround"]
        assert {activity["kind"] for activity in day["activities"]} == {"sight", "food"}
        times = [activity["time"] for activity in day["activities"]]
        assert times == sorted(set(times))


async def test_model_can_query_and_correct_a_submission(tmp_path):
    draft = {
        "transport": [],
        "days": [
            {
                "title": "老城漫步",
                "area": "老城",
                "gettingAround": "从街区入口步行。",
                "activities": [
                    {
                        "time": "09:00",
                        "kind": "sight",
                        "name": "中山路",
                        "area": "老城",
                        "detail": "逛老城。",
                    },
                    {
                        "time": "12:00",
                        "kind": "food",
                        "name": "沙茶面",
                        "area": "老城",
                        "detail": "尝本地面食。",
                    },
                ],
            }
        ],
        "notices": [],
    }
    tool_calls = []

    def respond(request: httpx.Request):
        body = json.loads(request.content)
        assert request.url.path == "/chat/completions"
        assert request.headers["Authorization"] == "Bearer fixture-key"
        assert body["thinking"] == {"type": "disabled"}
        if len(tool_calls) == 1:
            assert body["messages"][-1]["tool_call_id"] == "call-1"
            assert json.loads(body["messages"][-1]["content"]) == []
        if len(tool_calls) == 2:
            assert body["messages"][-1]["tool_call_id"] == "call-2"
            assert "时间递增" in body["messages"][-1]["content"]
        name, arguments = calls[len(tool_calls)]
        tool_calls.append(name)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "id": f"call-{len(tool_calls)}",
                                    "type": "function",
                                    "function": {"name": name, "arguments": json.dumps(arguments)},
                                }
                            ],
                        }
                    }
                ]
            },
        )

    invalid_day = {**draft["days"][0], "activities": list(reversed(draft["days"][0]["activities"]))}
    calls = [
        ("lookup_destination", {}),
        ("submit_itinerary", {**draft, "days": [invalid_day]}),
        ("submit_itinerary", draft),
    ]
    app = create_app(
        {"DEEPSEEK_API_KEY": "fixture-key"},
        model_transport=httpx.MockTransport(respond),
        settings_path=tmp_path / "model.sqlite",
    )
    async with api_client(app) as client:
        response = await client.post(
            f"{PREFIX}/itinerary", json={**TRIP, "origin": "厦门", "destination": "厦门", "days": 1}
        )
    assert response.status_code == 200
    assert response.json()["source"] == "agent"
    assert tool_calls == [name for name, _ in calls]


async def test_model_failure_falls_back_to_city_catalog(tmp_path):
    app = create_app(
        {"TRAVEL_AGENT_MODEL_URL": "http://model.test/v1", "TRAVEL_AGENT_MODEL_NAME": "fixture"},
        model_transport=httpx.MockTransport(lambda _: httpx.Response(503)),
        settings_path=tmp_path / "model.sqlite",
    )
    async with api_client(app) as client:
        known = await client.post(
            f"{PREFIX}/itinerary", json={**TRIP, "preferences": "不坐高铁，想坐飞机"}
        )
        unknown = await client.post(f"{PREFIX}/itinerary", json={**TRIP, "destination": "厦门"})
        past = await client.post(f"{PREFIX}/itinerary", json={**TRIP, "startDate": "2000-01-01"})
    assert known.status_code == 200
    assert known.json()["source"] == "local"
    assert "模型暂时不可用" in known.json()["notices"][0]
    assert known.json()["transport"][0]["mode"] == "flight"
    assert unknown.status_code == 502
    assert past.status_code == 422


async def test_saved_model_applies_to_chat_and_never_reuses_keys_across_origins(tmp_path):
    path = tmp_path / "model.sqlite"
    environment = {
        "TRAVEL_AGENT_MODEL_URL": "https://previous.test/v1",
        "TRAVEL_AGENT_MODEL_NAME": "default-model",
        "TRAVEL_AGENT_MODEL_TOKEN": "fixture-environment",
    }
    calls = []

    def respond(request):
        calls.append(
            (
                str(request.url),
                request.headers.get("Authorization"),
                json.loads(request.content)["model"],
            )
        )
        chunk = {"choices": [{"delta": {"content": "你打算去哪里？"}, "finish_reason": "stop"}]}
        sse = f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n"
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text=sse)

    transport = httpx.MockTransport(respond)
    endpoint = f"{PREFIX}/settings/model"
    question = {"messages": [{"role": "user", "content": "帮我安排一次旅行。"}]}
    app = create_app(environment, model_transport=transport, settings_path=path)
    async with api_client(app) as client:
        initial = await client.get(endpoint)
        assert initial.headers["cache-control"] == "no-store"
        assert initial.json()["key_configured"]
        assert "fixture-environment" not in initial.text
        updated = await client.put(
            endpoint,
            json={
                "base_url": "https://previous.test/v2/chat/completions",
                "model": "same-origin",
            },
        )
        assert updated.json()["base_url"] == "https://previous.test/v2"
        reply = await client.post(f"{PREFIX}/chat", json=question)
        assert "你打算去哪里" in reply.text
        assert calls[-1] == (
            "https://previous.test/v2/chat/completions",
            "Bearer fixture-environment",
            "same-origin",
        )

        changed = await client.put(
            endpoint, json={"base_url": "https://new.test/v1", "model": "next"}
        )
        assert changed.json()["key_configured"] is False
        await client.post(f"{PREFIX}/chat", json=question)
        assert calls[-1] == ("https://new.test/v1/chat/completions", None, "next")
        saved = await client.put(
            endpoint,
            json={
                "base_url": "https://new.test/v1",
                "model": "next",
                "api_key": "fixture-saved",
            },
        )
        assert saved.json()["key_configured"]
        assert "fixture-saved" not in saved.text

    restarted = create_app(environment, model_transport=transport, settings_path=path)
    async with api_client(restarted) as client:
        await client.post(f"{PREFIX}/chat", json=question)
        assert calls[-1] == ("https://new.test/v1/chat/completions", "Bearer fixture-saved", "next")
        cleared = await client.put(
            endpoint,
            json={
                "base_url": "https://new.test/v1",
                "model": "next",
                "api_key": None,
            },
        )
        assert cleared.json()["key_configured"] is False
        disabled = await client.put(endpoint, json={"base_url": "", "model": ""})
        assert disabled.json()["enabled"] is False
        assert not (await client.get(f"{PREFIX}/capabilities")).json()["modelEnabled"]
