"""Tests for the WebSocket observability channel and 3D knowledge-map data."""

from __future__ import annotations

import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

Headers = dict[str, str]
MakeAuth = Callable[..., Headers]

_DOC = (
    b"Refund Policy. Electronics may be returned within 30 days for a full refund. "
    b"Warranty covers manufacturing defects for 12 months. Shipping is free above 999 rupees."
)


def _token(headers: Headers) -> str:
    return headers["Authorization"].split(" ", 1)[1]


def _kb_with_doc(client: TestClient, headers: Headers) -> str:
    kb_id = client.post("/api/v1/knowledge-bases", json={"name": "KB"}, headers=headers).json()["data"]["id"]
    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        files={"file": ("policy.txt", _DOC, "text/plain")},
        headers=headers,
    )
    assert resp.status_code == 201
    return kb_id


def _conversation(client: TestClient, headers: Headers, kb_id: str) -> str:
    return client.post(
        f"/api/v1/knowledge-bases/{kb_id}/conversations", json={}, headers=headers
    ).json()["data"]["id"]


# ---- WebSocket ----
def test_ws_streams_real_events(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)
    conv_id = _conversation(client, headers, kb_id)

    events = []
    with client.websocket_connect(f"/api/v1/ws/query?token={_token(headers)}") as ws:
        ws.send_json({"conversation_id": conv_id, "query": "What is the refund period?"})
        while True:
            data = ws.receive_json()
            events.append(data)
            if data.get("event_type") == "persisted":
                break

    types = {e.get("event_type") for e in events}
    assert "QUERY_RECEIVED" in types
    assert "token" in types
    assert "final" in types
    assert "persisted" in types
    # Events carry real ordering + timing metadata for the 3D pipeline.
    stage_events = [e for e in events if e.get("stage")]
    assert all("event_id" in e and "elapsed_ms" in e for e in stage_events)


def test_ws_rejects_invalid_token(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/v1/ws/query?token=not-a-jwt") as ws:
            ws.receive_json()


def test_ws_persists_answer_even_if_client_leaves(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)
    conv_id = _conversation(client, headers, kb_id)

    # Open, send, then close immediately without draining — the worker continues.
    with client.websocket_connect(f"/api/v1/ws/query?token={_token(headers)}") as ws:
        ws.send_json({"conversation_id": conv_id, "query": "What is the refund period?"})
        ws.receive_json()  # consume at least the first event, then leave the block

    # The background worker persists the answer independently of the client; poll for it.
    persisted = False
    for _ in range(50):
        messages = client.get(
            f"/api/v1/conversations/{conv_id}", headers=headers
        ).json()["data"]["messages"]
        if any(m["role"] == "assistant" for m in messages):
            persisted = True
            break
        time.sleep(0.1)
    assert persisted


# ---- 3D knowledge map ----
def test_embedding_map_returns_real_points(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)

    resp = client.get(f"/api/v1/knowledge-bases/{kb_id}/embedding-map", headers=headers)
    assert resp.status_code == 200
    points = resp.json()["data"]["points"]
    assert len(points) >= 1
    for p in points:
        assert {"x", "y", "z", "chunk_id", "filename"} <= set(p)


def test_embedding_map_query_highlights_retrieved(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb_with_doc(client, headers)

    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/embedding-map/query",
        json={"query": "refund period electronics"},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["query_point"] is not None
    assert len(data["retrieved"]) >= 1
    assert any(p["retrieved"] for p in data["points"])


def test_embedding_map_authorization(client: TestClient, make_auth: MakeAuth) -> None:
    owner = make_auth("owner-viz@ninenine.dev")
    intruder = make_auth("intruder-viz@ninenine.dev")
    kb_id = _kb_with_doc(client, owner)
    assert client.get(f"/api/v1/knowledge-bases/{kb_id}/embedding-map", headers=intruder).status_code == 404
