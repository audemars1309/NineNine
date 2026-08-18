"""Integration tests for the authentication flow (SQLite-backed)."""

from __future__ import annotations

from fastapi.testclient import TestClient

_EMAIL = "sales@ninenine.dev"
_PASSWORD = "showroom-secret-1"


def _register(client: TestClient, email: str = _EMAIL, password: str = _PASSWORD) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Test User"},
    )
    assert resp.status_code == 201, resp.text


def _login_token(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/auth/login", json={"email": _EMAIL, "password": _PASSWORD}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["access_token"]


def test_register_then_login_then_me(client: TestClient) -> None:
    _register(client)
    token = _login_token(client)

    resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["email"] == _EMAIL


def test_duplicate_registration_conflicts(client: TestClient) -> None:
    _register(client)
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": _EMAIL, "password": _PASSWORD, "full_name": "Dupe"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "http_error"


def test_login_with_wrong_password_is_unauthorized(client: TestClient) -> None:
    _register(client)
    resp = client.post(
        "/api/v1/auth/login", json={"email": _EMAIL, "password": "wrong"}
    )
    assert resp.status_code == 401


def test_me_requires_authentication(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_me_rejects_garbage_token(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"}
    )
    assert resp.status_code == 401


def test_protected_metrics_overview(client: TestClient) -> None:
    _register(client)
    token = _login_token(client)
    resp = client.get(
        "/api/v1/metrics/overview", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    # Phase 1: telemetry is genuinely empty, not fabricated.
    assert data["telemetry_available"] is False
    assert data["totals"]["total_queries"] == 0

    # Weaker assertion documenting intent: unauthenticated access is blocked.
    assert client.get("/api/v1/metrics/overview").status_code == 401
