import json
import sqlite3
from contextlib import closing

import httpx
import pytest
from fastapi.testclient import TestClient

from travel.api import create_app
from travel.evaluations.cases import CASES, CaseOutput, EvaluationCase
from travel.evaluations.models import CheckResult
from travel.model_settings import ModelConfig

RUNS = "/api/evaluations/runs"


def test_evaluation_suite_persists_results_and_uses_isolated_fixtures(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAVEL_MODEL_URL", "https://model.example/v1")
    monkeypatch.setenv("TRAVEL_MODEL_NAME", "configured-model")
    monkeypatch.setenv("TRAVEL_STAY_URL", "https://stay.example/v1")
    monkeypatch.setenv("TRAVEL_MAX_REPLANS", "0")

    async def unexpected_network(*args, **kwargs):
        pytest.fail("离线评测发起了外部网络请求")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", unexpected_network)
    filename = str(tmp_path / "trips.sqlite")
    with TestClient(create_app(filename)) as client:
        catalogue = client.get("/api/evaluations/cases").json()
        assert len(catalogue) == 6 and client.get(RUNS).json() == []
        response = client.post(RUNS, json={})
        assert response.status_code == 201, response.text
        report = response.json()
        assert report["request_id"] == response.headers["X-Request-ID"]
        assert (report["passed_count"], report["failed_count"], report["error_count"]) == (6, 0, 0)
        assert [item["case"] for item in report["results"]] == catalogue
        assert all(item["checks"] and item["duration_ms"] >= 0 for item in report["results"])
        assert client.get("/api/logs/agent").json()["items"] == []
        assert any(entry["request_id"] == report["request_id"] and entry["route"] == RUNS
                   for entry in client.get("/api/logs/system").json()["items"])

    with closing(sqlite3.connect(filename)) as connection, connection:
        assert connection.execute("SELECT count(*) FROM versions").fetchone() == (0,)
        connection.execute("UPDATE evaluation_runs SET body = json_remove(body, '$.judge', '$.results[0].judge')")

    with TestClient(create_app(filename)) as restarted:
        summary, = restarted.get(RUNS).json()
        assert summary["id"] == report["id"] and "results" not in summary
        assert restarted.get(f"{RUNS}/{report['id']}").json() == report


def test_selected_cases_keep_assertion_failures_and_execution_errors(tmp_path, monkeypatch):
    async def assertion_failure(_client, _draft):
        return CaseOutput([CheckResult(label="结果比对", expected="预期结果", actual="不同的结果", passed=False)])

    async def execution_error(_client, _draft):
        raise RuntimeError("sensitive fixture details")

    monkeypatch.setitem(CASES, "normal-plan", EvaluationCase(CASES["normal-plan"].info, assertion_failure))
    monkeypatch.setitem(CASES, "budget-replan", EvaluationCase(CASES["budget-replan"].info, execution_error))

    with TestClient(create_app(str(tmp_path / "trips.sqlite"))) as client:
        ids = ["normal-plan", "budget-replan", "missing-requirements"]
        response = client.post(RUNS, json={"case_ids": ids})
        assert response.status_code == 201
        report = response.json()
        assert [result["case"]["id"] for result in report["results"]] == ids
        failed, errored, passed = report["results"]
        assert (failed["status"], errored["status"], passed["status"]) == ("failed", "error", "passed")
        assert failed["checks"][0]["actual"] == "不同的结果"
        assert "RuntimeError" in errored["error"] and "sensitive fixture details" not in errored["error"]
        assert (report["passed_count"], report["failed_count"], report["error_count"]) == (1, 1, 1)

        single = client.post(RUNS, json={"case_ids": ["missing-requirements"]}).json()
        assert single["passed_count"] == 1 and len(single["results"]) == 1
        for invalid in ([], ["absent"], ["normal-plan", "normal-plan"]):
            assert client.post(RUNS, json={"case_ids": invalid}).status_code == 422
        assert [item["id"] for item in client.get(RUNS).json()] == [single["id"], report["id"]]
        assert client.get(f"{RUNS}/unknown-run").status_code == 404


def test_model_judge_scores_ready_sample_itineraries_and_persists_feedback(tmp_path, monkeypatch):
    calls = []
    feedback = {
        "preference_fit": {"score": 4, "reason": "龙井村品茶符合茶文化偏好。"},
        "pacing": {"score": 3, "reason": "第二天的活动安排较密。"},
        "routing": {"score": 5, "reason": "同一天集中在相近区域。"},
        "practicality": {"score": 4, "reason": "活动标明了预约要求。"},
        "summary": "优先给第二天预留更多休息时间。",
    }

    async def judge_response(_transport, request):
        payload = json.loads(request.content)
        context = json.loads(payload["messages"][1]["content"])
        calls.append((str(request.url), request.headers.get("authorization"), payload["model"], context))
        assert payload["response_format"] == {"type": "json_object"}
        assert "preference_fit" in payload["messages"][0]["content"]
        assert "judge-fixture-key" not in request.content.decode()
        assert "booking_url" not in request.content.decode() and "trip_id" not in context
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(feedback),
                                                                "reasoning_content": "private reasoning"}}]})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", judge_response)
    filename = str(tmp_path / "trips.sqlite")
    with TestClient(create_app(filename, model_environment=ModelConfig())) as client:
        assert client.get("/api/evaluations/judge").json() == {"model": None}
        assert client.post(RUNS, json={"judge": True}).status_code == 422
        assert client.get(RUNS).json() == []
        client.post("/api/settings/llm", json={"base_url": "https://judge.example/v1", "model": "judge-v1",
                                              "api_key": "judge-fixture-key"}).raise_for_status()
        assert client.get("/api/evaluations/judge").json() == {"model": "judge-v1"}

        response = client.post(RUNS, json={"judge": True})
        assert response.status_code == 201, response.text
        report = response.json()
        assert report["passed_count"] == 6
        assert report["judge"] == {"model": "judge-v1", "rubric_version": "1", "average_score": 4.0,
                                   "scored_count": 4, "error_count": 0}
        assert len(calls) == 4 and {call[:3] for call in calls} == {
            ("https://judge.example/v1/chat/completions", "Bearer judge-fixture-key", "judge-v1")
        }
        assert any(call[3]["revision_request"] == "保持航班，换一家便宜的酒店" for call in calls)
        assert all(len(call[3]["days"]) == 4 and call[3]["requirements"]["interests"] for call in calls)
        results = {item["case"]["id"]: item["judge"] for item in report["results"]}
        assert results["normal-plan"]["feedback"] == feedback and results["normal-plan"]["score"] == 4
        assert results["missing-requirements"]["status"] == results["impossible-budget"]["status"] == "skipped"
        assert "judge-fixture-key" not in response.text and "private reasoning" not in response.text

    with TestClient(create_app(filename)) as restarted:
        assert restarted.get(f"{RUNS}/{report['id']}").json() == report
        assert restarted.get(RUNS).json()[0]["judge"] == report["judge"]


def test_judge_failures_keep_structured_evaluation_results(tmp_path, monkeypatch):
    async def judge_response(_transport, request):
        context = json.loads(json.loads(request.content)["messages"][1]["content"])
        if context["scenario"] == "生成四天行程":
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"pacing":{"score":6}}'}}]})
        return httpx.Response(429, content=b"private gateway detail")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", judge_response)
    app = create_app(str(tmp_path / "trips.sqlite"), model_environment=ModelConfig("https://judge.example", "judge"))
    with TestClient(app) as client:
        response = client.post(RUNS, json={"judge": True, "case_ids": ["normal-plan", "budget-replan"]})
        assert response.status_code == 201
        report = response.json()
        assert report["passed_count"] == 2 and report["error_count"] == 0
        assert report["judge"]["average_score"] is None and report["judge"]["error_count"] == 2
        invalid, limited = [item["judge"] for item in report["results"]]
        assert invalid["status"] == "error" and "格式" in invalid["message"]
        assert limited["status"] == "error" and "429" in limited["message"]
        assert "private gateway detail" not in response.text
