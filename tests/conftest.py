import os

# Configure an isolated in-memory database before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-0123456789-abcdefghijklmnop"
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing for tests only

from collections.abc import Callable, Iterator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

API = "/api/v1"
DEFAULT_PASSWORD = "Sup3rSecret!"

AuthHeaders = dict[str, str]


@pytest.fixture(autouse=True)
def _database() -> Iterator[None]:
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def make_user(client: TestClient) -> Callable[..., AuthHeaders]:
    def _make_user(email: str, password: str = DEFAULT_PASSWORD) -> AuthHeaders:
        resp = client.post(f"{API}/auth/register", json={"email": email, "password": password})
        assert resp.status_code == 201, resp.text
        resp = client.post(f"{API}/auth/login", json={"email": email, "password": password})
        assert resp.status_code == 200, resp.text
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    return _make_user


@pytest.fixture
def alice(make_user: Callable[..., AuthHeaders]) -> AuthHeaders:
    return make_user("alice@example.com")


@pytest.fixture
def bob(make_user: Callable[..., AuthHeaders]) -> AuthHeaders:
    return make_user("bob@example.com")


@pytest.fixture
def project(client: TestClient, alice: AuthHeaders) -> dict:
    resp = client.post(f"{API}/projects", json={"name": "Platform", "description": "Core work"}, headers=alice)
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.fixture
def make_task(client: TestClient, alice: AuthHeaders, project: dict) -> Callable[..., dict]:
    def _make_task(headers: AuthHeaders | None = None, project_id: int | None = None, **fields: object) -> dict:
        body = {"title": "Task", **fields}
        resp = client.post(f"{API}/projects/{project_id or project['id']}/tasks", json=body, headers=headers or alice)
        assert resp.status_code == 201, resp.text
        return resp.json()

    return _make_task
