"""Users must never be able to read or change another user's data."""

from fastapi.testclient import TestClient

from tests.conftest import API


def test_other_user_cannot_access_project(client: TestClient, bob: dict, project: dict) -> None:
    url = f"{API}/projects/{project['id']}"
    assert client.get(url, headers=bob).status_code == 404
    assert client.patch(url, json={"name": "Hijacked"}, headers=bob).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404


def test_other_user_cannot_create_task_in_project(client: TestClient, bob: dict, project: dict) -> None:
    resp = client.post(f"{API}/projects/{project['id']}/tasks", json={"title": "Sneaky"}, headers=bob)
    assert resp.status_code == 404


def test_other_user_cannot_access_task(client: TestClient, alice: dict, bob: dict, make_task) -> None:
    task = make_task(title="Private")
    url = f"{API}/tasks/{task['id']}"
    assert client.get(url, headers=bob).status_code == 404
    assert client.patch(url, json={"title": "Hijacked"}, headers=bob).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404
    # Still intact for the owner.
    assert client.get(url, headers=alice).json()["title"] == "Private"


def test_lists_only_include_own_data(client: TestClient, alice: dict, bob: dict, project: dict, make_task) -> None:
    make_task(title="Alice task")
    bob_project = client.post(f"{API}/projects", json={"name": "Bob project"}, headers=bob).json()
    make_task(headers=bob, project_id=bob_project["id"], title="Bob task")

    alice_tasks = client.get(f"{API}/tasks", headers=alice).json()
    bob_tasks = client.get(f"{API}/tasks", headers=bob).json()
    assert [t["title"] for t in alice_tasks["items"]] == ["Alice task"]
    assert [t["title"] for t in bob_tasks["items"]] == ["Bob task"]

    bob_projects = client.get(f"{API}/projects", headers=bob).json()
    assert [p["name"] for p in bob_projects["items"]] == ["Bob project"]


def test_filtering_by_foreign_project_returns_nothing(client: TestClient, bob: dict, project: dict, make_task) -> None:
    make_task(title="Alice task")
    resp = client.get(f"{API}/tasks", params={"project_id": project["id"]}, headers=bob)
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_cannot_move_task_into_foreign_project(client: TestClient, alice: dict, bob: dict, make_task) -> None:
    bob_project = client.post(f"{API}/projects", json={"name": "Bob project"}, headers=bob).json()
    task = make_task(title="Mine")
    resp = client.patch(f"{API}/tasks/{task['id']}", json={"project_id": bob_project["id"]}, headers=alice)
    assert resp.status_code == 404
    assert client.get(f"{API}/tasks/{task['id']}", headers=alice).json()["project_id"] == task["project_id"]
