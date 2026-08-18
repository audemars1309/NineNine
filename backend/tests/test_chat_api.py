"""Integration tests for the chat / RAG API (offline fake providers)."""

from __future__ import annotations

import json
from collections.abc import Callable

from fastapi.testclient import TestClient

Headers = dict[str, str]
MakeAuth = Callable[..., Headers]

_DOC = (
    b"Refund Policy. Electronics may be returned within 30 days of purchase for a "
    b"full refund. Warranty covers manufacturing defects for 12 months. Shipping is "
    b"free on orders above 999 rupees."
)
_QUESTION = "What is the refund period for electronics?"


def _kb_with_doc(client: TestClient, headers: Headers) -> str:
    kb_id = client.post(
        "/api/v1/knowledge-bases", json={"name": "Support"}, headers=headers
    ).json()["data"]["id"]
    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        files={"file": ("policy.txt", _DOC, "text/plain")},
        headers=headers,
    )
    assert resp.status_code == 201
    assert (
        client.get(f"/api/v1/documents/{resp.json()['data']['id']}", headers=headers)
        .json()["data"]["status"]
        == "completed"
    )
    return kb_id


def _conversation(client: TestClient, headers: Headers, kb_id: str) -> str:
    return client.post(
        f"/api/v1/knowledge-bases/{kb_id}/conversations", json={}, headers=headers
    ).json()["data"]["id"]


def test_query_produces_grounded_answer_with_real_analysis(
    client: TestClient, make_auth: MakeAuth
) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)
    conv_id = _conversation(client, headers, kb_id)

    resp = client.post(
        f"/api/v1/conversations/{conv_id}/query",
        json={"query": _QUESTION},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    analysis = data["analysis"]

    assert data["answer"].strip()
    assert "30 days" in data["answer"]
    # Real execution trace, not a fixed animation.
    assert analysis["cache"]["hit"] is False
    assert analysis["node_states"]["hybrid_retrieval"] == "completed"
    assert analysis["node_states"]["final_answer"] == "completed"
    # Exactly one LLM tier node ran.
    llm_nodes = [
        analysis["node_states"][n] for n in ("small_llm", "medium_llm", "large_llm")
    ]
    assert llm_nodes.count("completed") == 1
    # Citations point at the real source document.
    assert analysis["citations"]
    assert analysis["citations"][0]["filename"] == "policy.txt"
    # Grounding + cost are real numbers.
    assert analysis["grounding"]["verdict"] is True
    assert analysis["cost"]["baseline_usd"] >= analysis["cost"]["actual_usd"]
    assert analysis["llm"]["provider"] == "fake"


def test_repeated_query_hits_cache(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)
    conv_id = _conversation(client, headers, kb_id)

    client.post(
        f"/api/v1/conversations/{conv_id}/query", json={"query": _QUESTION}, headers=headers
    )
    second = client.post(
        f"/api/v1/conversations/{conv_id}/query", json={"query": _QUESTION}, headers=headers
    ).json()["data"]

    assert second["analysis"]["cache"]["hit"] is True
    assert second["analysis"]["node_states"]["hybrid_retrieval"] == "skipped"
    assert second["analysis"]["cost"]["actual_usd"] == 0.0


def test_streaming_endpoint_emits_events_and_final(
    client: TestClient, make_auth: MakeAuth
) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)
    conv_id = _conversation(client, headers, kb_id)

    resp = client.post(
        f"/api/v1/conversations/{conv_id}/stream",
        json={"query": _QUESTION},
        headers=headers,
    )
    assert resp.status_code == 200
    events = [
        json.loads(line[len("data: ") :])
        for line in resp.text.splitlines()
        if line.startswith("data: ")
    ]
    types = {e["event_type"] for e in events}
    assert "token" in types
    assert "final" in types
    assert "persisted" in types
    # Real stage events are present.
    stages = {e.get("event_type") for e in events}
    assert "QUERY_RECEIVED" in stages or any(
        e.get("stage") == "retrieval" for e in events
    )


def test_conversation_authorization(client: TestClient, make_auth: MakeAuth) -> None:
    owner = make_auth("owner-chat@ninenine.dev")
    intruder = make_auth("intruder-chat@ninenine.dev")
    kb_id = _kb_with_doc(client, owner)
    conv_id = _conversation(client, owner, kb_id)

    assert client.get(f"/api/v1/conversations/{conv_id}", headers=intruder).status_code == 404
    assert (
        client.post(
            f"/api/v1/conversations/{conv_id}/query",
            json={"query": _QUESTION},
            headers=intruder,
        ).status_code
        == 404
    )


def test_metrics_reflect_real_queries(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)
    conv_id = _conversation(client, headers, kb_id)
    client.post(
        f"/api/v1/conversations/{conv_id}/query", json={"query": _QUESTION}, headers=headers
    )

    overview = client.get("/api/v1/metrics/overview", headers=headers).json()["data"]
    assert overview["telemetry_available"] is True
    assert overview["totals"]["total_queries"] == 1
    assert overview["cost"]["baseline_cost_usd"] >= overview["cost"]["total_cost_usd"]
    assert overview["models"]["model_distribution"]  # at least one model recorded
    assert overview["cost"]["attribution"]  # savings attribution present

    models = client.get("/api/v1/metrics/models", headers=headers).json()["data"]
    assert len(models) >= 1
    budget = client.get("/api/v1/metrics/budget", headers=headers).json()["data"]
    assert "daily_utilization" in budget
