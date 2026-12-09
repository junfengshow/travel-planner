import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from travel.api import create_app
from travel.models import Pin, TripInput, TZ
from travel.providers.contracts import Providers
from travel.providers.demo import DemoProvider
from travel.workflow import execute, expired_scopes


def demo_providers(provider=None, timeout=1):
    demo = provider or DemoProvider()
    return Providers(demo, demo, demo, demo, dict.fromkeys(("transport", "stay", "activity", "route"), "demo"), timeout)


def request_data(**overrides):
    first = datetime.now(TZ).date() + timedelta(days=14)
    return {
        "origin": "北京", "destination": "杭州", "start_date": first.isoformat(),
        "end_date": (first + timedelta(days=3)).isoformat(), "travelers": 2,
        "budget_yuan": 10000, "interests": ["自然风光", "历史人文", "茶文化"],
    } | overrides


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "trips.sqlite"), demo_providers()))


def generate(client, **overrides):
    response = client.post("/api/trips", json=request_data(**overrides))
    assert response.status_code == 200, response.text
    return response.json()


def mutate(client, version, path, **body):
    response = client.post(f"/api/trips/{version['trip_id']}/{path}", json={"base_version": version["number"], **body})
    assert response.status_code == 200, response.text
    return response.json()


def test_requirements_asks_for_key_data(client):
    result = client.post("/api/requirements", json={"origin": "北京", "destination": "杭州"}).json()
    assert result["requirements"] is None
    assert set(result["questions"]) == {"start_date", "end_date", "travelers", "budget_yuan"}
    result = client.post("/api/requirements", json=request_data()).json()
    assert result["requirements"]["timezone"] == "Asia/Shanghai"
    assert not result["questions"]


def test_workflow_nodes_expose_real_questions_and_configured_tools(tmp_path):
    demo = demo_providers()
    providers = Providers(demo.transport, demo.stay, demo.activity, demo.route, demo.modes | {"route": "osrm"})
    client = TestClient(create_app(str(tmp_path / "trips.sqlite"), providers, max_replans=1))
    response = client.get("/api/workflow/nodes")
    response.raise_for_status()
    nodes = response.json()

    questions = client.post("/api/requirements", json={}).json()["questions"]
    assert nodes["requirements"]["questions"] == list(questions.values())
    assert nodes["requirements"]["tools"] == nodes["check"]["tools"] == []
    assert nodes["interpret_revision"]["mode"] == "model"
    assert nodes["interpret_revision"]["tools"][0]["entrypoint"] == "complete_chat"

    for name, entrypoint in {
        "transport": "TransportProvider.transport",
        "stay": "StayProvider.stays",
        "activity": "ActivityProvider.activities",
        "itinerary": "RouteTool.transfer",
    }.items():
        tool, = nodes[name]["tools"]
        assert tool["entrypoint"] == entrypoint and tool["input"] and tool["output"]
        assert tool["provider"] == ("osrm" if name == "itinerary" else "demo")
    assert "最多自动重排 1 轮" in nodes["prepare_retry"]["rules"][0]


def test_normal_generation_routes_cost_and_booking(client):
    version = generate(client)
    plan = version["plan"]
    assert plan["status"] == "ready" and plan["cost_complete"]
    assert len(plan["days"]) == 4 and len(plan["legs"]) == 2
    assert all(len(candidates) > 1 for candidates in version["pools"].values())
    assert plan["total_minor"] == sum(cost["quote"]["amount_minor"] for cost in plan["costs"])
    assert version["attempts"][0]["stages"] == ["transport", "stay", "activity", "itinerary", "check"]
    assert all(leg["quote"]["status"] == "demo" and leg["quote"]["booking_url"].startswith("https://")
               and leg["quote"]["expires_at"] for leg in plan["legs"])
    for day in plan["days"]:
        for event in day["events"]:
            if transfer := event["route_before"]:
                assert transfer["route"]["minutes"] + transfer["buffer_minutes"] >= 0


def test_budget_replan_keeps_booked_flight(client):
    draft = request_data()
    booked = {"slot": "outbound", "name": "已订 CA 示例航班", "mode": "flight", "paid_minor": 290000,
              "start": draft["start_date"] + "T08:00:00+08:00", "end": draft["start_date"] + "T10:10:00+08:00"}
    version = generate(client, budget_yuan=8000, booked=[booked])
    first, *later = version["attempts"]
    assert first["plan"]["budget_gap_minor"] > 0
    assert 1 <= len(later) <= 2
    assert later[0]["stages"] == ["stay", "itinerary", "check"]
    assert all("transport" not in attempt["stages"] for attempt in later)
    assert version["plan"]["total_minor"] <= 800000
    assert version["plan"]["status"] == "ready"
    assert version["plan"]["legs"][0] == first["plan"]["legs"][0] == version["locks"][0]["leg"]


def test_locked_flight_hotel_edit_diff_and_versions(client):
    original = generate(client)
    outbound = original["plan"]["legs"][0]
    locked = mutate(client, original, "lock", item_id=outbound["id"], locked=True)
    updated = mutate(client, locked, "edit", text="保持航班，换一家便宜的酒店")
    assert updated["number"] == 3
    assert updated["plan"]["status"] == "ready"
    assert updated["plan"]["stay"]["id"] != original["plan"]["stay"]["id"]
    assert updated["plan"]["legs"] == original["plan"]["legs"]
    assert updated["plan"]["activities"] == original["plan"]["activities"]
    assert updated["locks"][0]["leg"] == outbound
    assert updated["price_delta_minor"] < 0
    assert {"price", "details", "schedule"} <= {change["kind"] for change in updated["changes"]}
    assert updated["attempts"][0]["stages"] == ["stay", "itinerary", "check"]
    history = client.get(f"/api/trips/{updated['trip_id']}/versions").json()
    assert [entry["number"] for entry in history] == [3, 2, 1]
    assert client.get(f"/api/trips/{updated['trip_id']}/versions/1").json() == original
    stale = client.post(f"/api/trips/{updated['trip_id']}/edit", json={"base_version": 1, "text": "换酒店"})
    assert stale.status_code == 409


def test_supplier_timeout_returns_other_results_and_can_retry(client):
    partial = generate(client, simulate_timeout="stay")
    plan = partial["plan"]
    assert plan["status"] == "partial" and not plan["cost_complete"] and plan["stay"] is None
    assert len(plan["legs"]) == 2 and plan["activities"]
    assert {notice["code"] for notice in plan["notices"]} == {"timeout"}
    assert any(issue["code"] == "missing_stay" for issue in plan["issues"])
    updated = mutate(client, partial, "refresh")
    assert updated["plan"]["status"] == "ready" and updated["plan"]["stay"]
    assert updated["plan"]["legs"] == partial["plan"]["legs"]
    assert updated["attempts"][0]["stages"] == ["stay", "itinerary", "check"]


def test_impossible_budget_reports_conflict_after_two_replans(client):
    version = generate(client, budget_yuan=500)
    assert len(version["attempts"]) == 3
    assert version["plan"]["status"] == "conflict" and version["plan"]["budget_gap_minor"] > 0
    issue = next(item for item in version["plan"]["issues"] if item["code"] == "budget")
    assert issue["adjustable"] and issue["rerun"]


def test_activity_only_edit_keeps_other_days_and_lock(client):
    version = generate(client)
    events = version["plan"]["days"][1]["events"]
    activity = next(event for event in events if event["kind"] == "activity")
    locked = mutate(client, version, "lock", item_id=activity["item_id"], locked=True)
    changed = mutate(client, locked, "edit", text="第二天轻松一点")
    found = next(event for event in changed["plan"]["days"][1]["events"] if event["item_id"] == activity["item_id"])
    assert (found["start"], found["end"]) == (activity["start"], activity["end"])
    assert [(day["date"], day["events"]) for index, day in enumerate(locked["plan"]["days"]) if index != 1] == [
        (day["date"], day["events"]) for index, day in enumerate(changed["plan"]["days"]) if index != 1
    ]
    assert sum(event["kind"] == "activity" for event in changed["plan"]["days"][1]["events"]) == 1


def test_expired_locked_quote_queries_original_id():
    class RecordingDemo(DemoProvider):
        requests = []

        async def transport(self, query, slots, mode):
            self.requests.append((query.ids, slots))
            return await super().transport(query, slots, mode)

    async def scenario():
        provider = RecordingDemo()
        providers = demo_providers(provider)
        now = datetime.now(timezone.utc)
        old = await execute(providers, now=now, draft=TripInput.model_validate(request_data()))
        leg = old["plan"].legs[0]
        lock = Pin(slot=leg.slot, leg=leg)
        future = now + timedelta(minutes=31)
        scopes = expired_scopes(old["plan"], future)
        renewed = await execute(providers, now=future, req=old["req"], locks=[lock], plan=old["plan"],
                                pools=old["pools"], scopes=scopes, refresh=scopes)
        new_leg = renewed["locks"][0].leg
        assert new_leg.id == leg.id and new_leg.start == leg.start and new_leg.end == leg.end
        assert new_leg.quote.expires_at > future
        assert (leg.id,) in [ids for ids, _ in provider.requests]
        assert not any(issue.code == "expired_quote" for issue in renewed["plan"].issues)

    asyncio.run(scenario())


def test_langgraph_searches_concurrently_and_real_timeout_is_isolated():
    class BarrierDemo(DemoProvider):
        def __init__(self):
            self.entered = set()
            self.ready = asyncio.Event()

        async def rendezvous(self, name):
            self.entered.add(name)
            if len(self.entered) == 3:
                self.ready.set()
            await self.ready.wait()

        async def transport(self, query, slots, mode):
            await self.rendezvous("transport")
            return await super().transport(query, slots, mode)

        async def activities(self, query):
            await self.rendezvous("activity")
            return await super().activities(query)

        async def stays(self, query):
            await self.rendezvous("stay")
            await asyncio.sleep(5)
            return await super().stays(query)

    async def scenario():
        demo = BarrierDemo()
        state = await execute(demo_providers(demo, .15), draft=TripInput.model_validate(request_data()))
        assert demo.entered == {"transport", "stay", "activity"}
        assert state["pools"].transport and state["pools"].activity
        assert state["plan"].status == "partial"
        assert state["plan"].notices[0].code == "timeout"

    asyncio.run(scenario())


def test_overlapping_booked_activities_report_day_and_stop(client):
    draft = request_data()
    day = (datetime.fromisoformat(draft["start_date"]) + timedelta(days=1)).date().isoformat()
    bookings = [
        {"name": "已订 A", "slot": "activity", "paid_minor": 10000, "location_id": "tea",
         "start": day + "T10:00:00+08:00", "end": day + "T12:00:00+08:00"},
        {"name": "已订 B", "slot": "activity", "paid_minor": 10000, "location_id": "lake",
         "start": day + "T11:00:00+08:00", "end": day + "T12:00:00+08:00"},
    ]
    version = generate(client, booked=bookings)
    assert version["plan"]["status"] == "conflict"
    issue = next(issue for issue in version["plan"]["issues"] if issue["code"] == "overlap")
    assert issue["date"] == day and set(issue["item_ids"]) == {"booked-1", "booked-2"}
    assert issue["rerun"] == []
    assert len(version["attempts"]) == 1


def test_check_agent_reports_time_zone_opening_and_connection():
    from travel.agents.check import CheckAgent
    from travel.destinations import local

    async def scenario():
        state = await execute(demo_providers(), draft=TripInput.model_validate(request_data()))
        plan = state["plan"]
        first_day = plan.days[0]
        activity = next(event for event in first_day.events if event.kind == "activity")
        hotel = next(event for event in first_day.events if event.id == "hotel-checkin")
        # 保留有效区间起点，并构造违反营业窗口、时区和换乘缓冲的事件。
        activity.start = hotel.end
        activity.end = local(first_day.date, 22)
        flight = first_day.events[0]
        flight.start = flight.start.astimezone(timezone.utc)
        issues = CheckAgent().run(state["req"], plan, [], state["now"])
        for code, item_id in [("timezone", flight.id), ("opening_hours", activity.id), ("connection", activity.id)]:
            assert any(issue.code == code and issue.date == first_day.date and item_id in issue.item_ids for issue in issues)

    asyncio.run(scenario())


def test_route_timeout_keeps_itinerary_with_estimates(client):
    version = generate(client, simulate_timeout="route")
    plan = version["plan"]
    assert plan["status"] == "partial"
    assert plan["stay"] and len(plan["legs"]) == 2 and plan["activities"]
    assert any(notice["code"] == "route_fallback" for notice in plan["notices"])
    assert any(cost["category"] == "route" and cost["quote"]["status"] == "estimated" for cost in plan["costs"])


def test_model_settings_persist_and_never_return_key(tmp_path, monkeypatch):
    from stat import S_IMODE

    monkeypatch.setenv("TRAVEL_MODEL_URL", "https://initial.example/v1")
    monkeypatch.setenv("TRAVEL_MODEL_NAME", "initial-model")
    monkeypatch.setenv("TRAVEL_MODEL_TOKEN", "test-environment-token")
    database = str(tmp_path / "trips.sqlite")
    path = "/api/settings/llm"
    client = TestClient(create_app(database, demo_providers()))
    assert client.get(path).json() == {
        "base_url": "https://initial.example/v1", "model": "initial-model", "key_configured": True,
    }

    # 同源保存允许继承环境 Key；跨源保存清除旧 Key。
    same_origin = client.post(path, json={"base_url": "https://initial.example/v2", "model": "other-model"})
    assert same_origin.json()["key_configured"]
    target = {"base_url": "http://127.0.0.1:11434/v1/chat/completions/", "model": "local-model"}
    switched = client.post(path, json=target)
    assert switched.json() == {
        "base_url": "http://127.0.0.1:11434/v1", "model": "local-model", "key_configured": False,
    }
    secret = "test-stored-token"
    saved = client.post(path, json=target | {"api_key": secret})
    assert saved.status_code == 200 and saved.json()["key_configured"]
    assert secret not in saved.text
    assert saved.headers["Cache-Control"] == "no-store"
    kept = client.post(path, json=target | {"model": "updated-model"})
    assert kept.json()["key_configured"]

    reloaded = TestClient(create_app(database, demo_providers()))
    snapshot = reloaded.get(path)
    assert snapshot.json()["model"] == "updated-model" and snapshot.json()["key_configured"]
    assert secret not in snapshot.text
    assert snapshot.headers["Cache-Control"] == "no-store"
    assert S_IMODE((tmp_path / "trips.sqlite.llm.sqlite").stat().st_mode) == 0o600
    cleared = reloaded.post(path, json=target | {"api_key": None})
    assert not cleared.json()["key_configured"]


def test_model_settings_reject_invalid_requests_without_echoing_key(client):
    path = "/api/settings/llm"
    for draft in (
        {"base_url": "not-a-url", "model": "model", "api_key": "test-malformed-token"},
        {"base_url": "https://user:test-malformed-token@example.test/v1", "model": "model"},
        {"base_url": "https://model.example.test/v1", "model": "", "api_key": "test-malformed-token"},
        {"base_url": "https://model.example.test/v1", "model": "model", "api_key": {"bad": "test-malformed-token"}},
    ):
        response = client.post(path, json=draft)
        assert response.status_code == 422
        assert "test-malformed-token" not in response.text
        assert response.headers["Cache-Control"] == "no-store"


def test_model_settings_take_effect_on_next_natural_language_edit(client, monkeypatch):
    import json
    from functools import partial

    import httpx

    request_details = []

    def model_response(request):
        payload = json.loads(request.content)
        request_details.append((str(request.url), payload["model"], request.headers.get("Authorization")))
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"scope":"budget","budget_yuan":12000}',
                                     "reasoning_content": "excluded-model-reasoning"}}],
            "usage": {"prompt_tokens": 60, "completion_tokens": 9, "total_tokens": 69},
        })

    mock_client = partial(httpx.AsyncClient, transport=httpx.MockTransport(model_response))
    monkeypatch.setattr("travel.agents.revision.httpx.AsyncClient", mock_client)

    version = generate(client)
    path = "/api/settings/llm"
    first_url = "https://first.example.test/v1"
    second_url = "https://second.example.test/v1"
    saved = client.post(path, json={"base_url": first_url, "model": "first-model", "api_key": "test-first-token"})
    assert saved.status_code == 200
    assert client.get("/api/health").json()["model"] == "openai-compatible"
    updated = mutate(client, version, "edit", text="按计划调整一下")
    assert updated["requirements"]["budget_yuan"] == 12000
    runs_path = f"/api/trips/{version['trip_id']}/runs"
    summary = client.get(runs_path).json()[0]
    execution = client.get(f"{runs_path}/{summary['id']}")
    model_call = next(step for step in execution.json()["steps"] if step["name"] == "llm")
    assert model_call["input"]["messages"][-1]["content"] == "按计划调整一下"
    assert json.loads(model_call["output"]["content"])["budget_yuan"] == 12000
    assert model_call["output"]["usage"]["total_tokens"] == 69
    assert "test-first-token" not in execution.text
    assert "excluded-model-reasoning" not in execution.text

    saved = client.post(path, json={"base_url": second_url, "model": "second-model"})
    assert saved.status_code == 200 and not saved.json()["key_configured"]
    mutate(client, updated, "edit", text="再帮我调整下一版")
    assert request_details == [
        (first_url + "/chat/completions", "first-model", "Bearer test-first-token"),
        (second_url + "/chat/completions", "second-model", None),
    ]

    disabled = client.post(path, json={"base_url": "", "model": ""})
    assert disabled.status_code == 200
    assert client.get("/api/health").json()["model"] == "local-rules"


def test_deepseek_flash_default_uses_local_rules_until_key_is_saved(tmp_path, monkeypatch):
    import json
    from functools import partial

    import httpx

    for name in ("TRAVEL_MODEL_URL", "TRAVEL_MODEL_NAME", "TRAVEL_MODEL_TOKEN", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    requests = []

    def model_response(request):
        payload = json.loads(request.content)
        requests.append((str(request.url), payload["model"], payload["thinking"], request.headers.get("Authorization")))
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"scope":"budget","budget_yuan":12000}'}}],
        })

    monkeypatch.setattr("travel.agents.revision.httpx.AsyncClient",
                        partial(httpx.AsyncClient, transport=httpx.MockTransport(model_response)))
    client = TestClient(create_app(str(tmp_path / "trips.sqlite"), demo_providers()))
    defaults = {"base_url": "https://api.deepseek.com", "model": "deepseek-flash"}
    path = "/api/settings/llm"
    assert client.get(path).json() == defaults | {"key_configured": False}
    assert client.get("/api/health").json()["model"] == "local-rules"
    version = generate(client)
    updated = mutate(client, version, "edit", text="把总预算改成 11000")
    assert updated["requirements"]["budget_yuan"] == 11000
    assert not requests

    client.post(path, json=defaults | {"api_key": "test-deepseek-token"}).raise_for_status()
    result = mutate(client, updated, "edit", text="按规划调整一下")
    assert result["requirements"]["budget_yuan"] == 12000
    assert requests == [
        ("https://api.deepseek.com/chat/completions", "deepseek-flash", {"type": "disabled"}, "Bearer test-deepseek-token"),
    ]


def test_revision_prompt_is_used_by_next_call_and_persists_after_restart(tmp_path, monkeypatch):
    from travel.chat_model import ChatAnswer
    from travel.model_settings import ModelConfig

    messages = []

    async def complete(_client, _config, payload):
        messages.append(payload["messages"][0])
        return ChatAnswer('{"scope":"budget","budget_yuan":12000}')

    monkeypatch.setattr("travel.agents.revision.complete_chat", complete)
    database = str(tmp_path / "trips.sqlite")
    config = ModelConfig(base_url="https://model.example.test/v1", model="test-model")
    client = TestClient(create_app(database, demo_providers(), model_environment=config))
    path = "/api/settings/prompts/revision"
    version = generate(client)

    response = client.get(path)
    response.raise_for_status()
    initial = response.json()
    assert initial["model_enabled"] and initial["content"] == initial["default_content"]
    assert response.headers["Cache-Control"] == "no-store"

    custom = "解析旅行修改请求。\n只返回包含 scope 的 JSON 对象。"
    saved = client.put(path, json={"content": custom})
    saved.raise_for_status()
    assert saved.json()["content"] == custom
    for invalid in ("   ", "字" * (initial["max_length"] + 1)):
        response = client.put(path, json={"content": invalid})
        assert response.status_code == 422
    assert client.get(path).json()["content"] == custom

    updated = mutate(client, version, "edit", text="把总预算调整到 12000")
    candidate = version["pools"]["stay"][0]
    assert messages[0]["role"] == "system"
    assert messages[0]["content"].startswith(custom + " 候选：")
    assert candidate["id"] in messages[0]["content"] and candidate["name"] in messages[0]["content"]

    reloaded = TestClient(create_app(database, demo_providers(), model_environment=config))
    assert reloaded.get(path).json() == saved.json()
    reset = reloaded.put(path, json={"content": None})
    reset.raise_for_status()
    assert reset.json() == initial
    mutate(reloaded, updated, "edit", text="保持当前预算")
    assert messages[1]["content"].startswith(initial["content"] + " 候选：")


def test_deepseek_environment_key_stays_on_official_origin(tmp_path, monkeypatch):
    from travel.model_settings import ModelSettings

    monkeypatch.delenv("TRAVEL_MODEL_URL", raising=False)
    monkeypatch.delenv("TRAVEL_MODEL_NAME", raising=False)
    monkeypatch.setenv("TRAVEL_MODEL_TOKEN", "unbound-test-token")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "deepseek-test-token")
    filename = tmp_path / "model.sqlite"
    default = ModelSettings(filename).current()
    assert default.enabled and default.api_key == "deepseek-test-token"

    monkeypatch.setenv("TRAVEL_MODEL_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.delenv("TRAVEL_MODEL_TOKEN")
    custom = ModelSettings(filename).current()
    assert custom.api_key is None and not custom.model


def test_execution_trace_records_agent_steps_tool_outputs_and_rounds(client):
    version = generate(client, budget_yuan=8000)
    base = f"/api/trips/{version['trip_id']}/runs"
    listing = client.get(base)
    assert listing.status_code == 200
    summary, = listing.json()
    assert summary["version"] == 1 and summary["source"] == "recorded" and "steps" not in summary
    run = client.get(f"{base}/{summary['id']}").json()
    assert run["input"]["budget_yuan"] == 8000
    assert run["duration_ms"] >= 0
    assert any(step["name"] == "requirements" and step["output"]["requirements"]["origin"] == "北京"
               for step in run["steps"])

    tools = [step for step in run["steps"] if step["kind"] == "tool"]
    for name in ("transport", "stay", "activity", "route"):
        step = next(step for step in tools if step["name"] == name)
        assert step["parent_id"] is not None and step["duration_ms"] >= 0
        assert step["input"]["provider"] == "demo" and step["output"]
    provider_step = next(step for step in tools if step["name"] == "transport")
    assert len(provider_step["output"]["items"]) > len(version["plan"]["legs"])
    assert any(step["name"] == "prepare_retry" and step["round"] == 1 for step in run["steps"])
    assert [step["round"] for step in run["steps"] if step["name"] == "check"] == [0, 1]


def test_execution_trace_preserves_timeout_partial_results_and_failed_edit(client):
    version = generate(client, simulate_timeout="stay")
    trip_path = f"/api/trips/{version['trip_id']}"
    base = f"{trip_path}/runs"
    initial = client.get(base).json()[0]
    run = client.get(f"{base}/{initial['id']}").json()
    timeout = next(step for step in run["steps"] if step["name"] == "stay" and step["kind"] == "tool")
    assert run["status"] == "partial" and timeout["status"] == "timeout"
    assert timeout["output"]["scope"] == "stay"
    response = client.post(f"{trip_path}/edit", json={"base_version": 1, "text": "无法解析的操作"})
    assert response.status_code == 422
    failed, saved = client.get(base).json()
    assert failed["version"] is None and failed["status"] == "failed" and saved["id"] == initial["id"]
    failure = client.get(f"{base}/{failed['id']}").json()
    assert failure["input"]["text"] == "无法解析的操作" and failure["error"]
    assert failure["steps"][0]["status"] == "error"


def test_execution_trace_legacy_snapshot_and_trip_scoped_access(client, tmp_path):
    import sqlite3
    from contextlib import closing

    version = generate(client)
    trip_id = version["trip_id"]
    with closing(sqlite3.connect(tmp_path / "trips.sqlite")) as connection, connection:
        connection.execute("DELETE FROM trip_runs WHERE trip_id = ?", (trip_id,))
    base = f"/api/trips/{trip_id}/runs"
    summary, = client.get(base).json()
    assert summary["source"] == "snapshot" and summary["id"] == "version-1"
    snapshot = client.get(f"{base}/{summary['id']}").json()
    assert snapshot["steps"][0]["output"]["stages"] == version["attempts"][0]["stages"]
    assert snapshot["steps"][-1]["output"]["transport"] == version["pools"]["transport"]
    other = generate(client)
    other_summary, = client.get(f"/api/trips/{other['trip_id']}/runs").json()
    assert client.get(f"{base}/{other_summary['id']}").status_code == 404


def test_system_logs_and_agent_logs_are_separate_and_correlate(client):
    with client:
        review = client.post("/api/requirements", json={"origin": "北京"})
        incomplete = client.post("/api/trips", json={"origin": "北京"})
        completed = client.post("/api/trips", json=request_data(simulate_timeout="stay"))
        invalid = client.post("/api/settings/llm?secret=query-secret", json={"api_key": "body-secret"})
        assert invalid.status_code == 422

        system = client.get("/api/logs/system")
        events = system.json()["items"]
        assert system.headers["Cache-Control"] == "no-store"
        assert [(row["event"], row["status_code"]) for row in events] == [
            ("http_request", 422), ("http_request", 200), ("http_request", 200),
            ("http_request", 200), ("service_started", None),
        ]
        assert events[0]["route"] == "/api/settings/llm" and events[0]["level"] == "warning"
        assert events[1]["request_id"] == completed.headers["X-Request-ID"]
        assert events[1]["duration_ms"] >= 0
        assert "query-secret" not in system.text and "body-secret" not in system.text
        assert client.get("/api/logs/system").json()["items"] == events

        agents = client.get("/api/logs/agent?limit=1").json()
        run, = agents["items"]
        assert run["trip_id"] == completed.json()["trip_id"] and run["version"] == 1
        assert run["status"] == "partial" and run["request_id"] == events[1]["request_id"]
        assert "steps" not in run
        page = client.get("/api/logs/agent", params={"before": agents["next_cursor"]}).json()
        assert [(row["operation"], row["status"], row["trip_id"], row["request_id"]) for row in page["items"]] == [
            ("generate", "needs_input", None, incomplete.headers["X-Request-ID"]),
            ("requirements", "needs_input", None, review.headers["X-Request-ID"]),
        ]
        assert page["next_cursor"] is None

        detail = client.get(f"/api/logs/agent/{run['id']}").json()
        assert detail["input"] is None and all(step["output"] is None and step["input"] is None for step in detail["steps"])
        assert any(step["kind"] == "tool" and step["name"] == "stay" and step["status"] == "timeout"
                   for step in detail["steps"])
        trip_detail = client.get(f"/api/trips/{run['trip_id']}/runs/{run['id']}").json()
        assert trip_detail["input"]["origin"] == "北京"

    tail = client.get("/api/logs/system?limit=1").json()
    assert tail["items"][0]["event"] == "service_stopped"
    earlier = client.get("/api/logs/system", params={"before": tail["next_cursor"]}).json()
    assert earlier["items"][0]["route"] == "/api/trips/{trip_id}/runs/{run_id}"
    assert all(row["event"] != "service_stopped" for row in earlier["items"])


def test_failed_initial_generation_is_logged_without_a_trip(tmp_path):
    class BrokenDemo(DemoProvider):
        async def stays(self, _query):
            raise RuntimeError("private error details")

    app = create_app(str(tmp_path / "trips.sqlite"), demo_providers(BrokenDemo()))
    with TestClient(app, raise_server_exceptions=False) as client:
        failed = client.post("/api/trips", json=request_data())
        assert failed.status_code == 500
        system = client.get("/api/logs/system").json()["items"][0]
        assert system["status_code"] == 500 and system["level"] == "error"
        assert system["error_type"] == "RuntimeError" and system["request_id"] == failed.headers["X-Request-ID"]
        run, = client.get("/api/logs/agent").json()["items"]
        assert run["status"] == "failed" and run["trip_id"] is None and run["request_id"] == system["request_id"]
        detail = client.get(f"/api/logs/agent/{run['id']}")
        assert any(step["status"] == "error" and step["name"] == "stay" for step in detail.json()["steps"])
        assert "private error details" not in detail.text


@pytest.mark.parametrize("legacy_trip_id", ["TEXT", "TEXT NOT NULL"])
def test_log_upgrade_keeps_existing_execution_records(client, tmp_path, legacy_trip_id):
    import sqlite3
    from contextlib import closing

    version = generate(client)
    trip_path = f"/api/trips/{version['trip_id']}/runs"
    original, = client.get(trip_path).json()
    filename = str(tmp_path / "trips.sqlite")
    with closing(sqlite3.connect(filename)) as connection, connection:
        connection.execute("ALTER TABLE trip_runs RENAME TO current_runs")
        connection.execute(f"""
            CREATE TABLE trip_runs (trip_id {legacy_trip_id}, run_id TEXT NOT NULL, body TEXT NOT NULL,
                                    PRIMARY KEY (trip_id, run_id))
        """)
        connection.execute("INSERT INTO trip_runs SELECT trip_id, run_id, json_remove(body, '$.request_id') FROM current_runs")
        connection.execute("DROP TABLE current_runs")

    with TestClient(create_app(filename, demo_providers())) as upgraded:
        old, = upgraded.get("/api/logs/agent").json()["items"]
        assert old["id"] == original["id"] and old["request_id"] is None
        detail = upgraded.get(f"{trip_path}/{old['id']}").json()
        assert detail["input"]["origin"] == "北京" and detail["steps"]
        assert upgraded.post("/api/requirements", json={}).status_code == 200
        assert [row["trip_id"] for row in upgraded.get("/api/logs/agent").json()["items"]] == [None, version["trip_id"]]


def test_clear_logs_by_category_preserves_trip_history(client, tmp_path):
    trip = generate(client)
    client.post("/api/requirements", json={})
    system_path, agent_path = "/api/logs/system", "/api/logs/agent"
    trip_path = f"/api/trips/{trip['trip_id']}"
    agents = client.get(agent_path).json()["items"]
    detached, linked = agents
    assert detached["trip_id"] is None and linked["trip_id"] == trip["trip_id"]
    assert client.get(system_path).json()["items"]

    assert client.delete(system_path).status_code == 204
    assert client.get(system_path).json() == {"items": [], "next_cursor": None}
    assert client.get(agent_path).json()["items"] == agents
    health = client.get("/api/health")
    system = client.get(system_path).json()["items"]
    assert [event["request_id"] for event in system] == [health.headers["X-Request-ID"]]

    assert client.delete(agent_path).status_code == 204
    assert client.get(agent_path).json() == {"items": [], "next_cursor": None}
    assert client.get(system_path).json()["items"] == system
    assert client.get(f"{agent_path}/{detached['id']}").status_code == 404
    assert client.get(f"{agent_path}/{linked['id']}").status_code == 404

    filename = str(tmp_path / "trips.sqlite")
    with TestClient(create_app(filename, demo_providers())) as restarted:
        assert restarted.get(agent_path).json()["items"] == []
        assert restarted.get(trip_path).json() == trip
        detail = restarted.get(f"{trip_path}/runs/{linked['id']}").json()
        assert detail["input"]["origin"] == "北京" and detail["steps"]
        assert restarted.delete(agent_path).status_code == 204
        review = restarted.post("/api/requirements", json=request_data())
        new, = restarted.get(agent_path).json()["items"]
        assert new["request_id"] == review.headers["X-Request-ID"]
