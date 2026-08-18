"""Regression tests for the production 'chat stuck after retrieval' bug.

On Postgres, pgvector returns chunk embeddings as numpy arrays, so the reranker's
cosine produced numpy.float64 scores. Those flowed into the SSE event metadata
(RERANKING_COMPLETED's `confidence`), where json.dumps raised TypeError. Because
that is not an LLMError, the narrow SSE handler let it escape, aborting the stream
after "retrieval completed" with no terminal event — the frontend hung forever.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable

import numpy as np
from app.models.document_chunk import DocumentChunk
from app.services.retrieval.reranker import rerank
from fastapi.testclient import TestClient

Headers = dict[str, str]
MakeAuth = Callable[..., Headers]


def _chunk(content: str, embedding) -> DocumentChunk:
    c = DocumentChunk()
    c.id = uuid.uuid4()
    c.document_id = uuid.uuid4()
    c.content = content
    c.embedding = embedding
    c.chunk_index = 0
    c.char_start = 0
    c.char_end = len(content)
    c.page_number = None
    return c


def test_rerank_scores_are_plain_json_serializable_floats() -> None:
    # Simulate pgvector (production): embeddings come back as numpy arrays.
    chunks = [
        _chunk("refund electronics within 30 days", np.array([0.1, 0.2, 0.3, 0.4])),
        _chunk("shipping is free above 999", np.array([0.4, 0.3, 0.2, 0.1])),
    ]
    scored = rerank(
        query="refund electronics",
        query_embedding=[0.1, 0.2, 0.3, 0.4],
        candidates=chunks,
    )
    top_score = scored[0][1]
    # Must be a plain float (not numpy.float64) and JSON-serializable.
    assert type(top_score) is float
    json.dumps({"confidence": round(top_score, 4)})  # would raise before the fix


def _kb_and_conversation(client: TestClient, headers: Headers) -> str:
    kb_id = client.post(
        "/api/v1/knowledge-bases", json={"name": "KB"}, headers=headers
    ).json()["data"]["id"]
    return client.post(
        f"/api/v1/knowledge-bases/{kb_id}/conversations", json={}, headers=headers
    ).json()["data"]["id"]


class _BoomOrchestrator:
    """Stands in for the orchestrator; raises a non-LLMError mid-stream."""

    def stream(self, **_kwargs):
        yield {
            "event_type": "RETRIEVAL_COMPLETED", "stage": "retrieval",
            "status": "completed", "ts": "", "elapsed_ms": 1.0, "metadata": {},
        }
        raise ValueError("unexpected failure after retrieval")


def test_sse_emits_terminal_error_event_on_unexpected_exception(
    client: TestClient, make_auth: MakeAuth, monkeypatch
) -> None:
    headers = make_auth()
    conv_id = _kb_and_conversation(client, headers)
    monkeypatch.setattr(
        "app.api.v1.routes.chat.build_orchestrator", lambda _db: _BoomOrchestrator()
    )

    resp = client.post(
        f"/api/v1/conversations/{conv_id}/stream",
        json={"query": "anything"},
        headers=headers,
    )
    assert resp.status_code == 200
    events = [
        json.loads(line[len("data: "):])
        for line in resp.text.splitlines()
        if line.startswith("data: ")
    ]
    # The client must always receive a terminal 'error' event — never a silent hang.
    assert any(e.get("event_type") == "error" for e in events)
