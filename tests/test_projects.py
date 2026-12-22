from fastapi.testclient import TestClient

from tests.conftest import API


def test_create_and_get_project(client: TestClient, alice: dict) -> None:
    resp = client.post(f"{API}/projects", json={"name": "  Billing  ", "description": "Invoices"}, headers=alice)
    assert resp.status_code == 201
    created = resp.json()
    assert created["name"] == "Billing"
    fetched = client.get(f"{API}/projects/{created['id']}", headers=alice).json()
    assert fetched == created


def test_project_name_must_be_unique_per_owner(client: TestClient, alice: dict, bob: dict) -> None:
    assert client.post(f"{API}/projects", json={"name": "Ops"}, headers=alice).status_code == 201
    assert client.post(f"{API}/projects", json={"name": "ops"}, headers=alice).status_code == 409
    # A different user may reuse the same name.
    assert client.post(f"{API}/projects", json={"name": "Ops"}, headers=bob).status_code == 201


def test_project_validation(client: TestClient, alice: dict) -> None:
    assert client.post(f"{API}/projects", json={"name": ""}, headers=alice).status_code == 422
    assert client.post(f"{API}/projects", json={"name": "x" * 121}, headers=alice).status_code == 422
    assert client.post(f"{API}/projects", json={}, headers=alice).status_code == 422


def test_list_projects_paginates_and_searches(client: TestClient, alice: dict) -> None:
    for name in ["Alpha", "Beta", "Gamma", "Alpine"]:
        client.post(f"{API}/projects", json={"name": name}, headers=alice)

    page1 = client.get(f"{API}/projects", params={"page": 1, "page_size": 3}, headers=alice).json()
    assert page1["total"] == 4 and page1["pages"] == 2 and len(page1["items"]) == 3
    assert page1["items"][0]["name"] == "Alpine"  # newest first

    page2 = client.get(f"{API}/projects", params={"page": 2, "page_size": 3}, headers=alice).json()
    assert [p["name"] for p in page2["items"]] == ["Alpha"]

    search = client.get(f"{API}/projects", params={"q": "alp"}, headers=alice).json()
    assert {p["name"] for p in search["items"]} == {"Alpha", "Alpine"}


def test_list_projects_rejects_bad_pagination(client: TestClient, alice: dict) -> None:
    assert client.get(f"{API}/projects", params={"page": 0}, headers=alice).status_code == 422
    assert client.get(f"{API}/projects", params={"page_size": 101}, headers=alice).status_code == 422


def test_update_project(client: TestClient, alice: dict, project: dict) -> None:
    resp = client.patch(f"{API}/projects/{project['id']}", json={"description": "Updated"}, headers=alice)
    assert resp.status_code == 200
    assert resp.json()["description"] == "Updated"
    assert resp.json()["name"] == "Platform"


def test_update_project_to_duplicate_name_conflicts(client: TestClient, alice: dict, project: dict) -> None:
    other = client.post(f"{API}/projects", json={"name": "Other"}, headers=alice).json()
    resp = client.patch(f"{API}/projects/{other['id']}", json={"name": "platform"}, headers=alice)
    assert resp.status_code == 409


def test_delete_project_cascades_tasks(client: TestClient, alice: dict, project: dict, make_task) -> None:
    task = make_task(title="Will be removed")
    assert client.delete(f"{API}/projects/{project['id']}", headers=alice).status_code == 204
    assert client.get(f"{API}/projects/{project['id']}", headers=alice).status_code == 404
    assert client.get(f"{API}/tasks/{task['id']}", headers=alice).status_code == 404


def test_missing_project_returns_404(client: TestClient, alice: dict) -> None:
    resp = client.get(f"{API}/projects/12345", headers=alice)
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Project not found"
    assert resp.json()["request_id"] == resp.headers["X-Request-ID"]


def test_projects_require_authentication(client: TestClient) -> None:
    assert client.get(f"{API}/projects").status_code == 401
    assert client.post(f"{API}/projects", json={"name": "x"}).status_code == 401
