from datetime import timedelta

import jwt
from fastapi.testclient import TestClient

from app.core.security import create_access_token, hash_password, verify_password
from tests.conftest import API, DEFAULT_PASSWORD


def register(client: TestClient, email: str = "dev@example.com", password: str = DEFAULT_PASSWORD, **extra):
    return client.post(f"{API}/auth/register", json={"email": email, "password": password, **extra})


def test_register_returns_user_without_password(client: TestClient) -> None:
    resp = register(client, full_name="Dev User")
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "dev@example.com"
    assert body["full_name"] == "Dev User"
    assert body["is_active"] is True
    assert "password" not in body and "hashed_password" not in body


def test_register_normalizes_email_and_rejects_duplicates(client: TestClient) -> None:
    assert register(client, email="Dev@Example.com").json()["email"] == "dev@example.com"
    resp = register(client, email="DEV@example.COM")
    assert resp.status_code == 409
    assert "already exists" in resp.json()["detail"]


def test_register_rejects_weak_password(client: TestClient) -> None:
    assert register(client, password="short1").status_code == 422
    assert register(client, password="onlyletters").status_code == 422
    assert register(client, password="1234567890").status_code == 422


def test_register_rejects_invalid_email(client: TestClient) -> None:
    resp = register(client, email="not-an-email")
    assert resp.status_code == 422
    assert resp.json()["request_id"]


def test_login_returns_bearer_token(client: TestClient) -> None:
    register(client)
    resp = client.post(f"{API}/auth/login", json={"email": "DEV@example.com", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600
    assert body["access_token"].count(".") == 2


def test_login_with_wrong_password_fails(client: TestClient) -> None:
    register(client)
    resp = client.post(f"{API}/auth/login", json={"email": "dev@example.com", "password": "Wrong-pass1"})
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"] == "Bearer"
    assert resp.json()["detail"] == "Incorrect email or password"


def test_login_with_unknown_email_fails_with_same_message(client: TestClient) -> None:
    resp = client.post(f"{API}/auth/login", json={"email": "ghost@example.com", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Incorrect email or password"


def test_me_returns_current_user(client: TestClient, alice: dict) -> None:
    resp = client.get(f"{API}/auth/me", headers=alice)
    assert resp.status_code == 200
    assert resp.json()["email"] == "alice@example.com"


def test_me_requires_token(client: TestClient) -> None:
    resp = client.get(f"{API}/auth/me")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Not authenticated"


def test_me_rejects_malformed_token(client: TestClient) -> None:
    resp = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert resp.status_code == 401


def test_me_rejects_expired_token(client: TestClient, alice: dict) -> None:
    token = create_access_token(1, expires_delta=timedelta(seconds=-5))
    resp = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_me_rejects_token_signed_with_other_key(client: TestClient, alice: dict) -> None:
    forged = jwt.encode({"sub": "1", "iat": 0, "exp": 9999999999, "type": "access"}, "x" * 40, algorithm="HS256")
    resp = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert resp.status_code == 401


def test_me_rejects_token_for_missing_user(client: TestClient) -> None:
    token = create_access_token(999)
    resp = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_password_hashing_roundtrip() -> None:
    hashed = hash_password("Correct-horse-1")
    assert hashed != "Correct-horse-1"
    assert verify_password("Correct-horse-1", hashed)
    assert not verify_password("correct-horse-1", hashed)
    assert not verify_password("anything", "not-a-bcrypt-hash")


def test_long_passphrases_are_fully_significant() -> None:
    base = "pässwörd-" * 12  # well over bcrypt's 72-byte limit
    hashed = hash_password(base + "1")
    assert verify_password(base + "1", hashed)
    assert not verify_password(base + "2", hashed)
