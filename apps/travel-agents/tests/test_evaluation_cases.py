from fastapi.testclient import TestClient

from travel.api import create_app

CASES = "/api/evaluations/cases"
RUNS = "/api/evaluations/runs"


def test_custom_case_uses_saved_input_and_assertions_and_keeps_history(tmp_path):
    database = str(tmp_path / "trips.sqlite")
    draft = {
        "title": "上海三日行程",
        "scenario": "custom-plan",
        "origin": "上海",
        "days": 3,
        "travelers": 1,
        "budget_yuan": 16000,
        "assertions": [{"field": "days", "operator": "eq", "expected": 3}],
    }

    with TestClient(create_app(database)) as client:
        assert len(client.get(CASES).json()) == 6
        assert client.post(CASES, json={**draft, "assertions": []}).status_code == 422
        created = client.post(CASES, json=draft)
        assert created.status_code == 201, created.text
        case = created.json()
        case_id = case["id"]
        path = f"{CASES}/{case_id}"
        assert client.get(path).json() == case
        assert len(client.get(CASES).json()) == 7
        result = client.post(RUNS, json={"case_ids": [case_id]})
        assert result.status_code == 201, result.text
        report = result.json()
        first, = report["results"]
        assert first["status"] == "passed"
        assert first["checks"] == [{"label": "行程天数", "expected": "3", "actual": "3", "passed": True}]
        assert first["case"] == {"id": case_id, "title": draft["title"], "revision": 1}

        changed_draft = {**draft, "revision": 1, "title": "修改后的断言",
                         "assertions": [{"field": "days", "operator": "eq", "expected": 4}]}
        edited = client.put(path, json=changed_draft)
        assert edited.status_code == 200 and edited.json()["revision"] == 2
        assert client.put(path, json=changed_draft).status_code == 409
        assert client.delete(f"{path}?revision=1").status_code == 409
        changed_run = client.post(RUNS, json={"case_ids": [case_id]}).json()
        second, = changed_run["results"]
        assert second["status"] == "failed"
        assert second["checks"][0] == {"label": "行程天数", "expected": "4", "actual": "3", "passed": False}
        assert second["case"]["revision"] == 2
        assert client.delete(f"{path}?revision=2").status_code == 204
        assert client.get(path).status_code == 404
        assert client.post(RUNS, json={"case_ids": [case_id]}).status_code == 422

    with TestClient(create_app(database)) as restarted:
        assert len(restarted.get(CASES).json()) == 6
        assert restarted.get(f"{RUNS}/{report['id']}").json() == report
        assert restarted.get(f"{RUNS}/{changed_run['id']}").json() == changed_run


def test_builtin_cases_are_editable_and_empty_catalogue_stays_empty(tmp_path):
    database = str(tmp_path / "trips.sqlite")
    with TestClient(create_app(database)) as client:
        options = client.get(f"{CASES}/options").json()
        assert any(item["value"] == "custom-plan" for item in options["scenarios"])
        path = f"{CASES}/normal-plan"
        draft = client.get(path).json()
        draft.pop("id")
        draft["title"] = "修改内置用例"
        updated = client.put(path, json=draft)
        assert updated.status_code == 200
        assert updated.json()["revision"] == 2
        for case in client.get(CASES).json():
            assert client.delete(f"{CASES}/{case['id']}?revision={case['revision']}").status_code == 204
        assert client.get(CASES).json() == []
        assert client.post(RUNS, json={}).status_code == 422

    with TestClient(create_app(database)) as restarted:
        assert restarted.get(CASES).json() == []
