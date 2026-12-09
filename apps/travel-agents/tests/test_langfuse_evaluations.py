import json
import sqlite3
import stat
from base64 import b64encode
from contextlib import closing

import httpx
from fastapi.testclient import TestClient

from travel.api import create_app

RUNS = "/api/evaluations/runs"
SETTINGS = "/api/evaluations/langfuse"
CONFIG = "/api/settings/langfuse"
LANGFUSE_URL = "https://telemetry.example"


def configure_langfuse(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", LANGFUSE_URL)
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)


def test_langfuse_exports_experiment_scores_and_nested_steps(monkeypatch, tmp_path):
    for variable in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL", "LANGFUSE_HOST"):
        monkeypatch.delenv(variable, raising=False)
    batches = []
    items = []
    links = []

    async def fake_langfuse(_transport, request):
        assert request.url.host == "telemetry.example"
        expected_auth = b64encode(b"public-test:secret-test").decode()
        assert request.headers["Authorization"] == f"Basic {expected_auth}"
        path = request.url.path
        if path == "/api/public/projects":
            assert request.method == "GET"
            return httpx.Response(200, json={"data": [{"id": "project-test"}]})
        assert request.method == "POST"
        body = json.loads(request.content)
        if path == "/api/public/datasets":
            assert body["name"] == "travel-planner-regression-v1"
            return httpx.Response(200, json={"id": "dataset-test", "projectId": "project-test"})
        if path == "/api/public/dataset-items":
            items.append(body)
            return httpx.Response(200, json={"id": body["id"]})
        if path == "/api/public/ingestion":
            batches.append(body["batch"])
            return httpx.Response(207, json={"successes": [{"id": entry["id"]} for entry in body["batch"]], "errors": []})
        assert path == "/api/public/dataset-run-items"
        links.append(body)
        return httpx.Response(200, json={"datasetRunId": "run-test"})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", fake_langfuse)
    filename = tmp_path / "trips.sqlite"
    with TestClient(create_app(str(filename))) as client:
        assert client.get(CONFIG).json() == {"address_configured": False, "configured": False}
        assert client.post(CONFIG, json={"public_key": "public-test", "secret_key": "secret-test"}).status_code == 422
        saved = client.post(CONFIG, json={
            "base_url": f"{LANGFUSE_URL}/", "public_key": "public-test", "secret_key": "secret-test",
        })
        assert saved.status_code == 200, saved.text
        assert saved.json() == {"address_configured": True, "configured": True}
        assert saved.headers["Cache-Control"] == "no-store"
        assert client.get(SETTINGS).json() == {"configured": True}
        assert client.post(f"{CONFIG}/test").json() == {"connected": True}

    assert stat.S_IMODE((tmp_path / "trips.sqlite.langfuse.sqlite").stat().st_mode) == 0o600
    with TestClient(create_app(str(filename))) as client:
        assert client.get(CONFIG).json() == {"address_configured": True, "configured": True}
        response = client.post(RUNS, json={"case_ids": ["missing-requirements", "stay-timeout"], "langfuse": True})
        assert response.status_code == 201, response.text
        report = response.json()
        assert client.get(f"{RUNS}/{report['id']}").json() == report
        assert client.get("/api/logs/agent").json()["items"] == []

    assert report["langfuse"] == {"synced_count": 2, "error": None}
    assert LANGFUSE_URL not in response.text
    for selected, item, batch, link in zip(report["results"], items, batches, links, strict=True):
        trace = batch[0]["body"]
        assert batch[0]["type"] == "trace-create"
        assert trace["id"] == link["traceId"]
        assert trace["input"]["case_id"] == selected["case"]["id"]
        assert selected["status"] == "passed"
        assert selected["trace_id"] == trace["id"]
        assert "trace_url" not in selected
        assert link["datasetItemId"] == item["id"]
        assert link["runName"] == f"travel-eval-{report['id']}"
        assert {entry["body"]["name"]: entry["body"]["value"] for entry in batch if entry["type"] == "score-create"} == {
            "task_success": 1, "task_status": "passed",
        }

    requirement_spans, stay_spans = (
        [entry["body"] for entry in batch if entry["type"] == "span-create"] for batch in batches
    )
    assert [span["name"] for span in requirement_spans if "parentObservationId" not in span] == ["requirements"]
    assert [span["name"] for span in stay_spans if "parentObservationId" not in span] == ["generate", "refresh"]
    parent = next(span for span in stay_spans if span["name"] == "agent: stay" and span["level"] == "WARNING")
    timeout = next(span for span in stay_spans if span["name"] == "tool: stay" and span["level"] == "WARNING")
    assert timeout["parentObservationId"] == parent["id"]
    assert timeout["output"]["code"] == "timeout"
    assert "query" not in timeout["input"]


def test_langfuse_settings_keep_keys_on_same_address_and_reject_unsafe_changes(monkeypatch, tmp_path):
    configure_langfuse(monkeypatch)
    with TestClient(create_app(str(tmp_path / "trips.sqlite"))) as client:
        expected = {"address_configured": True, "configured": True}
        assert client.get(CONFIG).json() == expected
        assert client.post(CONFIG, json={}).json() == expected
        assert client.post(CONFIG, json={"base_url": f"{LANGFUSE_URL}/"}).json() == expected

        changed_address = "https://langfuse.example"
        changed = client.post(CONFIG, json={"base_url": changed_address})
        assert changed.status_code == 422
        assert client.get(CONFIG).json() == expected

        single_key = client.post(CONFIG, json={"base_url": LANGFUSE_URL, "secret_key": "single-test-secret"})
        assert single_key.status_code == 422 and "single-test-secret" not in single_key.text
        malformed = client.post(CONFIG, json={"base_url": LANGFUSE_URL, "secret_key": ["invalid-test-secret"]})
        assert malformed.status_code == 422 and "invalid-test-secret" not in malformed.text
        invalid_address = client.post(CONFIG, json={"base_url": [LANGFUSE_URL]})
        assert invalid_address.status_code == 422 and LANGFUSE_URL not in invalid_address.text

        cleared = client.post(CONFIG, json={"base_url": changed_address, "clear_keys": True})
        assert cleared.json() == {"address_configured": True, "configured": False}
        assert client.get(SETTINGS).json() == {"configured": False}


def test_langfuse_requires_keys_and_keeps_report_on_rejected_batch(monkeypatch, tmp_path):
    for variable in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(variable, raising=False)

    async def fake_langfuse(_transport, request):
        path = request.url.path
        if path == "/api/public/projects":
            assert request.method == "GET"
            return httpx.Response(401, json={"message": "test-only-authentication-details"})
        if path == "/api/public/datasets":
            return httpx.Response(200, json={"id": "dataset-test", "projectId": "project-test"})
        if path == "/api/public/dataset-items":
            return httpx.Response(200, json={})
        assert path == "/api/public/ingestion", path
        return httpx.Response(207, json={"successes": [], "errors": [{"status": 400, "message": "test rejection"}]})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", fake_langfuse)
    with TestClient(create_app(str(tmp_path / "trips.sqlite"))) as client:
        assert client.get(SETTINGS).json() == {"configured": False}
        assert client.post(RUNS, json={"langfuse": True}).status_code == 422
        assert client.get(RUNS).json() == []

        configure_langfuse(monkeypatch)
        connection = client.post(f"{CONFIG}/test")
        assert connection.status_code == 422
        assert "Public Key 和 Secret Key" in connection.json()["detail"]
        assert "test-only-authentication-details" not in connection.text
        response = client.post(RUNS, json={"case_ids": ["normal-plan"], "langfuse": True})
        assert response.status_code == 201, response.text
        report = response.json()
        assert report["passed_count"] == 1 and report["error_count"] == 0
        assert report["langfuse"]["synced_count"] == 0 and report["langfuse"]["error"]
        assert report["results"][0]["trace_id"] is None
        assert client.get(f"{RUNS}/{report['id']}").json() == report


def test_legacy_reports_expose_trace_ids_without_langfuse_urls(tmp_path):
    filename = tmp_path / "trips.sqlite"
    with TestClient(create_app(str(filename))) as client:
        report = client.post(RUNS, json={"case_ids": ["missing-requirements"]}).json()
        trace_id = "trace-test"
        report["langfuse"] = {"synced_count": 1, "url": f"{LANGFUSE_URL}/experiment", "error": None}
        report["results"][0]["trace_id"] = trace_id
        report["results"][0]["trace_url"] = f"{LANGFUSE_URL}/trace/{trace_id}"
        with closing(sqlite3.connect(filename)) as connection, connection:
            connection.execute("UPDATE evaluation_runs SET body = ? WHERE id = ?", (json.dumps(report), report["id"]))

        detail = client.get(f"{RUNS}/{report['id']}")
        history = client.get(RUNS)
        assert detail.status_code == 200 and history.status_code == 200
        assert LANGFUSE_URL not in detail.text and LANGFUSE_URL not in history.text
        assert detail.json()["results"][0]["trace_id"] == trace_id
