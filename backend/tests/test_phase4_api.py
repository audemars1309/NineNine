"""Integration tests for Phase 4 API surfaces."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient

Headers = dict[str, str]
MakeAuth = Callable[..., Headers]

_DOC = (
    b"Refund Policy. Electronics may be returned within 30 days for a full refund. "
    b"Warranty covers manufacturing defects for 12 months. Shipping is free above 999 rupees."
)


def _kb_with_doc(client: TestClient, headers: Headers) -> str:
    kb_id = client.post("/api/v1/knowledge-bases", json={"name": "KB"}, headers=headers).json()["data"]["id"]
    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        files={"file": ("policy.txt", _DOC, "text/plain")},
        headers=headers,
    )
    assert resp.status_code == 201
    return kb_id


# ---- Models registry ----
def test_models_endpoint_lists_registry_without_secrets(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    resp = client.get("/api/v1/models", headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert any(m["model_name"] == "gpt-4o-mini" for m in data)
    for m in data:
        assert "api_key" not in m and "endpoint" not in m  # never expose secrets/endpoints
        assert {"provider", "tier", "input_price_per_1k", "is_local", "enabled"} <= set(m)


def test_model_toggle_requires_superuser(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    model_id = client.get("/api/v1/models", headers=headers).json()["data"][0]["id"]
    resp = client.patch(f"/api/v1/models/{model_id}", json={"enabled": False}, headers=headers)
    assert resp.status_code == 403


# ---- Budget ----
def test_budget_get_and_update(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    assert client.get("/api/v1/budget", headers=headers).status_code == 200
    resp = client.put("/api/v1/budget", json={"daily_budget_usd": 5.0}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["config"]["daily_budget_usd"] == 5.0


# ---- Simulator ----
def test_simulator_estimate(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    resp = client.post(
        "/api/v1/simulator/estimate",
        json={"queries_per_day": 5000, "cache_hit_rate": 0.4},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["is_projection"] is True
    assert data["systems"]["ninenine"]["monthly_usd"] < data["systems"]["direct_llm"]["monthly_usd"]


# ---- Evaluation lab ----
def test_evaluation_run_direct_vs_full(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)

    assert client.get("/api/v1/evaluation/benchmarks", headers=headers).status_code == 200
    assert client.get("/api/v1/evaluation/variants", headers=headers).status_code == 200

    direct = client.post(
        "/api/v1/evaluation/runs",
        json={"knowledge_base_id": kb_id, "name": "Direct", "variant": "direct_llm"},
        headers=headers,
    )
    assert direct.status_code == 201, direct.text
    direct_agg = direct.json()["data"]["aggregates"]

    full = client.post(
        "/api/v1/evaluation/runs",
        json={"knowledge_base_id": kb_id, "name": "Full", "variant": "full_ninenine"},
        headers=headers,
    ).json()["data"]

    # Both produced measured results; accuracy is honestly unavailable (no labels).
    assert direct.json()["data"]["total_questions"] > 0
    assert direct_agg["accuracy"] is None
    # Full NineNine should not cost more on average than the direct-LLM baseline.
    assert full["aggregates"]["avg_cost_usd"] <= direct_agg["avg_cost_usd"] + 1e-6

    runs = client.get("/api/v1/evaluation/runs", headers=headers).json()["data"]
    assert len(runs) == 2
    detail = client.get(f"/api/v1/evaluation/runs/{full['id']}", headers=headers).json()["data"]
    assert len(detail["results"]) == full["total_questions"]


def test_evaluation_authorization(client: TestClient, make_auth: MakeAuth) -> None:
    owner = make_auth("owner-eval@ninenine.dev")
    intruder = make_auth("intruder-eval@ninenine.dev")
    kb_id = _kb_with_doc(client, owner)
    run_id = client.post(
        "/api/v1/evaluation/runs",
        json={"knowledge_base_id": kb_id, "name": "R", "variant": "standard_rag"},
        headers=owner,
    ).json()["data"]["id"]
    assert client.get(f"/api/v1/evaluation/runs/{run_id}", headers=intruder).status_code == 404
    # Intruder cannot run against the owner's KB.
    assert client.post(
        "/api/v1/evaluation/runs",
        json={"knowledge_base_id": kb_id, "name": "X", "variant": "standard_rag"},
        headers=intruder,
    ).status_code == 404


def test_eval_runs_do_not_inflate_chat_metrics(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)
    client.post(
        "/api/v1/evaluation/runs",
        json={"knowledge_base_id": kb_id, "name": "R", "variant": "standard_rag"},
        headers=headers,
    )
    # Eval telemetry uses source="eval"; the chat dashboard must stay at zero.
    overview = client.get("/api/v1/metrics/overview", headers=headers).json()["data"]
    assert overview["totals"]["total_queries"] == 0
