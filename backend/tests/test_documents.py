"""Integration tests for the document ingestion endpoints and pipeline.

Runs with EMBEDDING_PROVIDER=fake (deterministic, offline). Background processing
runs synchronously under the TestClient, so a GET after upload reflects the real
outcome — completed with stored chunks/embeddings, or failed — never fabricated.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from app.models.document_chunk import DocumentChunk
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

Headers = dict[str, str]
MakeAuth = Callable[..., Headers]


def _kb(client: TestClient, headers: Headers) -> str:
    resp = client.post("/api/v1/knowledge-bases", json={"name": "KB"}, headers=headers)
    return resp.json()["data"]["id"]


def _upload(
    client: TestClient,
    headers: Headers,
    kb_id: str,
    *,
    content: bytes = b"Refunds are accepted within 30 days of purchase for electronics.",
    filename: str = "policy.txt",
    content_type: str = "text/plain",
) -> dict:
    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        files={"file": (filename, content, content_type)},
        headers=headers,
    )
    return resp


def test_upload_processes_to_completed_with_embeddings(
    client: TestClient, make_auth: MakeAuth, db_session: Session
) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)

    resp = _upload(client, headers, kb_id)
    assert resp.status_code == 201, resp.text
    doc_id = resp.json()["data"]["id"]

    # Background processing has run; the document is now completed with chunks.
    detail = client.get(f"/api/v1/documents/{doc_id}", headers=headers).json()["data"]
    assert detail["status"] == "completed"
    assert detail["chunk_count"] >= 1
    assert detail["embedding_model"] == "fake-deterministic"

    # Chunks + embeddings are actually persisted with the configured dimension.
    chunks = list(
        db_session.execute(
            select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(doc_id))
        ).scalars()
    )
    assert len(chunks) == detail["chunk_count"]
    assert all(len(c.embedding) == 384 for c in chunks)
    assert all(c.char_end > c.char_start for c in chunks)


def test_unsupported_file_type_rejected(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)
    resp = _upload(
        client, headers, kb_id, filename="data.csv", content=b"a,b,c", content_type="text/csv"
    )
    assert resp.status_code == 415


def test_oversized_file_rejected(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)
    big = b"x" * (1024 * 1024 + 10)  # just over the 1 MB test limit
    resp = _upload(client, headers, kb_id, content=big, filename="big.txt")
    assert resp.status_code == 413


def test_empty_file_rejected(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)
    resp = _upload(client, headers, kb_id, content=b"", filename="empty.txt")
    assert resp.status_code == 400


def test_failed_processing_marks_failed_without_chunks(
    client: TestClient, make_auth: MakeAuth, db_session: Session
) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)
    # Whitespace-only file passes size validation but yields no extractable text.
    resp = _upload(client, headers, kb_id, content=b"   \n\n   \t  ", filename="blank.txt")
    assert resp.status_code == 201
    doc_id = resp.json()["data"]["id"]

    detail = client.get(f"/api/v1/documents/{doc_id}", headers=headers).json()["data"]
    assert detail["status"] == "failed"
    assert detail["chunk_count"] == 0
    assert detail["error_message"]  # a user-safe message is present

    chunks = db_session.execute(
        select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(doc_id))
    ).scalars().all()
    assert len(chunks) == 0  # no partial chunks on failure


def test_list_documents(client: TestClient, make_auth: MakeAuth) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)
    _upload(client, headers, kb_id, filename="a.txt")
    _upload(client, headers, kb_id, filename="b.txt")
    resp = client.get(f"/api/v1/knowledge-bases/{kb_id}/documents", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()["data"]) == 2


def test_delete_document_removes_chunks(
    client: TestClient, make_auth: MakeAuth, db_session: Session
) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)
    doc_id = _upload(client, headers, kb_id).json()["data"]["id"]

    assert client.delete(f"/api/v1/documents/{doc_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}", headers=headers).status_code == 404
    remaining = db_session.execute(
        select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(doc_id))
    ).scalars().all()
    assert remaining == []


def test_reprocess_creates_new_current_version(
    client: TestClient, make_auth: MakeAuth
) -> None:
    headers = make_auth()
    kb_id = _kb(client, headers)
    doc_id = _upload(client, headers, kb_id).json()["data"]["id"]

    resp = client.post(f"/api/v1/documents/{doc_id}/reprocess", headers=headers)
    assert resp.status_code == 200

    detail = client.get(f"/api/v1/documents/{doc_id}", headers=headers).json()["data"]
    assert detail["status"] == "completed"
    assert detail["chunk_count"] >= 1
    # Superseded version was cleaned up; the current version is v2.
    versions = detail["versions"]
    assert len(versions) == 1
    assert versions[0]["version_number"] == 2
    assert versions[0]["is_current"] is True


def test_user_cannot_access_others_document(
    client: TestClient, make_auth: MakeAuth
) -> None:
    owner = make_auth("owner2@ninenine.dev")
    intruder = make_auth("intruder2@ninenine.dev")
    kb_id = _kb(client, owner)
    doc_id = _upload(client, owner, kb_id).json()["data"]["id"]

    assert client.get(f"/api/v1/documents/{doc_id}", headers=intruder).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=intruder).status_code == 404
    assert (
        client.post(f"/api/v1/documents/{doc_id}/reprocess", headers=intruder).status_code
        == 404
    )
    # Intruder also cannot upload into the owner's KB.
    assert _upload(client, intruder, kb_id).status_code == 404
