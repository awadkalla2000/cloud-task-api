from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.services import tasks as task_service
from tests.conftest import API


def list_tasks(client: TestClient, headers: dict, **params) -> dict:
    resp = client.get(f"{API}/tasks", params=params, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def titles(page: dict) -> list[str]:
    return [t["title"] for t in page["items"]]


def test_create_task_with_defaults(make_task) -> None:
    task = make_task(title="  Write docs  ")
    assert task["title"] == "Write docs"
    assert task["status"] == "todo"
    assert task["priority"] == "medium"
    assert task["tags"] == []
    assert task["completed_at"] is None


def test_timestamps_are_timezone_aware(client: TestClient, alice: dict, make_task) -> None:
    task = make_task(title="Timestamps")
    fetched = client.get(f"{API}/tasks/{task['id']}", headers=alice).json()
    assert fetched["created_at"].endswith("Z") or fetched["created_at"].endswith("+00:00")


def test_create_task_normalizes_tags(make_task) -> None:
    task = make_task(title="Tagged", tags=["Backend", " api ", "backend"])
    assert task["tags"] == ["api", "backend"]


@pytest.mark.parametrize(
    "body",
    [
        {"title": ""},
        {"title": "x", "status": "finished"},
        {"title": "x", "priority": "critical"},
        {"title": "x", "due_date": "not-a-date"},
        {"title": "x", "tags": [" "]},
        {"title": "x", "tags": [f"t{i}" for i in range(11)]},
    ],
)
def test_create_task_validation(client: TestClient, alice: dict, project: dict, body: dict) -> None:
    resp = client.post(f"{API}/projects/{project['id']}/tasks", json=body, headers=alice)
    assert resp.status_code == 422


def test_get_update_delete_task(client: TestClient, alice: dict, make_task) -> None:
    task = make_task(title="Initial", priority="low")
    url = f"{API}/tasks/{task['id']}"
    assert client.get(url, headers=alice).json()["title"] == "Initial"

    resp = client.patch(url, json={"title": "Renamed", "priority": "urgent", "tags": ["ops"]}, headers=alice)
    assert resp.status_code == 200
    updated = resp.json()
    assert (updated["title"], updated["priority"], updated["tags"]) == ("Renamed", "urgent", ["ops"])

    assert client.patch(url, json={}, headers=alice).json()["title"] == "Renamed"
    assert client.delete(url, headers=alice).status_code == 204
    assert client.get(url, headers=alice).status_code == 404


def test_completing_task_sets_and_clears_completed_at(client: TestClient, alice: dict, make_task) -> None:
    task = make_task(title="Ship it")
    url = f"{API}/tasks/{task['id']}"
    done = client.patch(url, json={"status": "done"}, headers=alice).json()
    assert done["completed_at"] is not None
    reopened = client.patch(url, json={"status": "in_progress"}, headers=alice).json()
    assert reopened["completed_at"] is None


def test_task_created_as_done_has_completed_at(make_task) -> None:
    assert make_task(title="Already done", status="done")["completed_at"] is not None


def test_move_task_between_own_projects(client: TestClient, alice: dict, make_task) -> None:
    other = client.post(f"{API}/projects", json={"name": "Second"}, headers=alice).json()
    task = make_task(title="Movable")
    moved = client.patch(f"{API}/tasks/{task['id']}", json={"project_id": other["id"]}, headers=alice).json()
    assert moved["project_id"] == other["id"]


def test_missing_task_returns_404(client: TestClient, alice: dict) -> None:
    resp = client.get(f"{API}/tasks/999", headers=alice)
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Task not found"


@pytest.fixture
def seeded(client: TestClient, alice: dict, project: dict, make_task) -> dict:
    other = client.post(f"{API}/projects", json={"name": "Infra"}, headers=alice).json()
    make_task(
        title="Fix login bug", status="in_progress", priority="urgent", due_date="2026-01-10", tags=["bug", "auth"]
    )
    make_task(title="Write API docs", description="OpenAPI examples", priority="low", tags=["docs"])
    make_task(title="Rotate secrets", status="done", priority="high", due_date="2026-01-05", tags=["security"])
    make_task(
        title="Provision 100% uptime alerts",
        project_id=other["id"],
        priority="medium",
        due_date="2026-02-01",
        tags=["ops"],
    )
    return {"project": project, "other": other}


def test_filter_by_status_and_priority(client: TestClient, alice: dict, seeded: dict) -> None:
    assert titles(list_tasks(client, alice, status="done")) == ["Rotate secrets"]
    multi = list_tasks(client, alice, status=["todo", "in_progress"])
    assert set(titles(multi)) == {"Fix login bug", "Write API docs", "Provision 100% uptime alerts"}
    assert titles(list_tasks(client, alice, priority="urgent")) == ["Fix login bug"]


def test_filter_by_tag_project_and_search(client: TestClient, alice: dict, seeded: dict) -> None:
    assert titles(list_tasks(client, alice, tag="BUG")) == ["Fix login bug"]
    assert titles(list_tasks(client, alice, project_id=seeded["other"]["id"])) == ["Provision 100% uptime alerts"]
    assert titles(list_tasks(client, alice, q="openapi")) == ["Write API docs"]  # description match
    assert titles(list_tasks(client, alice, q="100%")) == ["Provision 100% uptime alerts"]  # wildcard escaped
    assert list_tasks(client, alice, q="%")["total"] == 1


def test_filter_by_due_date_range(client: TestClient, alice: dict, seeded: dict) -> None:
    page = list_tasks(client, alice, due_after="2026-01-06", due_before="2026-01-31")
    assert titles(page) == ["Fix login bug"]


def test_sort_by_priority_uses_severity_not_alphabet(client: TestClient, alice: dict, seeded: dict) -> None:
    desc = titles(list_tasks(client, alice, sort="priority", order="desc"))
    assert desc == ["Fix login bug", "Rotate secrets", "Provision 100% uptime alerts", "Write API docs"]
    asc = titles(list_tasks(client, alice, sort="priority", order="asc"))
    assert asc == list(reversed(desc))


def test_sort_by_due_date_puts_missing_dates_last(client: TestClient, alice: dict, seeded: dict) -> None:
    page = list_tasks(client, alice, sort="due_date", order="asc")
    assert titles(page) == ["Rotate secrets", "Fix login bug", "Provision 100% uptime alerts", "Write API docs"]


def test_sort_by_title(client: TestClient, alice: dict, seeded: dict) -> None:
    page = list_tasks(client, alice, sort="title", order="asc")
    assert titles(page) == sorted(titles(page))


def test_task_pagination(client: TestClient, alice: dict, seeded: dict) -> None:
    first = list_tasks(client, alice, page=1, page_size=3, sort="title", order="asc")
    second = list_tasks(client, alice, page=2, page_size=3, sort="title", order="asc")
    assert (first["total"], first["pages"], len(first["items"]), len(second["items"])) == (4, 2, 3, 1)
    assert not set(titles(first)) & set(titles(second))
    assert list_tasks(client, alice, page=9)["items"] == []


@pytest.mark.parametrize(
    "params",
    [{"sort": "owner_id"}, {"order": "sideways"}, {"page_size": 0}, {"status": "nope"}, {"due_before": "bad"}],
)
def test_invalid_list_parameters(client: TestClient, alice: dict, params: dict) -> None:
    assert client.get(f"{API}/tasks", params=params, headers=alice).status_code == 422


def test_unexpected_errors_return_json_500(client: TestClient, alice: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args, **_kwargs):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(task_service, "list_tasks", boom)
    resp = client.get(f"{API}/tasks", headers=alice, params={"due_after": date(2026, 1, 1).isoformat()})
    assert resp.status_code == 500
    body = resp.json()
    assert body["detail"] == "Internal server error"
    assert body["request_id"] == resp.headers["X-Request-ID"]
    assert "exploded" not in resp.text
