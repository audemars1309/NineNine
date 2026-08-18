"""Tests for health and version endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_is_alive(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert body["data"]["status"] == "alive"


def test_version_reports_name(client: TestClient) -> None:
    resp = client.get("/api/v1/version")
    assert resp.status_code == 200
    body = resp.json()
    assert body["data"]["name"] == "NineNine"
    assert "version" in body["data"]
