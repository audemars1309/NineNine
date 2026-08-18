"""Tests for the Supabase Storage backend and the ingestion pipeline over it.

Supabase's Storage REST API is simulated with httpx.MockTransport, so these tests
exercise the real SupabaseStorage code paths (upload / download / delete /
delete-prefix and pipeline retrieval) without any network or real credentials.
"""

from __future__ import annotations

import json

import httpx
import pytest
from app.core.security import hash_password
from app.models.document import Document, DocumentVersion
from app.models.enums import ProcessingStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.services.chunking import ChunkingService
from app.services.document_processing import DocumentProcessingService
from app.services.embeddings.fake_provider import FakeEmbeddingProvider
from app.services.storage import (
    InMemoryStorage,
    StorageError,
    SupabaseStorage,
    get_file_storage,
    reset_file_storage,
)
from sqlalchemy.orm import Session

_BUCKET = "documents"


def _mock_transport() -> tuple[httpx.MockTransport, dict[str, bytes]]:
    store: dict[str, bytes] = {}
    obj_prefix = f"/storage/v1/object/{_BUCKET}"

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        if path == "/storage/v1/bucket" and method == "POST":
            return httpx.Response(200, json={"name": _BUCKET})
        if path == f"/storage/v1/object/list/{_BUCKET}" and method == "POST":
            prefix = json.loads(request.content)["prefix"]
            names = [k[len(prefix):] for k in store if k.startswith(prefix)]
            return httpx.Response(200, json=[{"name": n} for n in names])
        if path == obj_prefix and method == "DELETE":  # bulk delete
            for key in json.loads(request.content)["prefixes"]:
                store.pop(key, None)
            return httpx.Response(200, json={})
        if path.startswith(obj_prefix + "/"):
            key = path[len(obj_prefix) + 1:]
            if method == "POST":
                store[key] = request.content
                return httpx.Response(200, json={"Key": key})
            if method == "GET":
                if key in store:
                    return httpx.Response(200, content=store[key])
                return httpx.Response(400, json={"error": "not found"})
        return httpx.Response(404)

    return httpx.MockTransport(handler), store


def _storage() -> SupabaseStorage:
    transport, _ = _mock_transport()
    return SupabaseStorage(
        url="https://proj.supabase.co",
        service_key="service-role-key",
        bucket=_BUCKET,
        client=httpx.Client(transport=transport),
    )


# ---- Storage operations ----
def test_save_and_read_roundtrip() -> None:
    storage = _storage()
    storage.save("kb/doc/v1.txt", b"hello supabase")
    assert storage.read("kb/doc/v1.txt") == b"hello supabase"


def test_read_missing_raises() -> None:
    with pytest.raises(StorageError):
        _storage().read("kb/doc/missing.txt")


def test_delete_removes_object() -> None:
    storage = _storage()
    storage.save("kb/doc/v1.txt", b"data")
    storage.delete("kb/doc/v1.txt")
    with pytest.raises(StorageError):
        storage.read("kb/doc/v1.txt")


def test_delete_prefix_removes_all_under_document() -> None:
    storage = _storage()
    storage.save("kb/doc/v1.txt", b"a")
    storage.save("kb/doc/v2.txt", b"b")
    storage.save("kb/other/v1.txt", b"c")
    storage.delete_prefix("kb/doc")
    with pytest.raises(StorageError):
        storage.read("kb/doc/v1.txt")
    with pytest.raises(StorageError):
        storage.read("kb/doc/v2.txt")
    assert storage.read("kb/other/v1.txt") == b"c"  # sibling untouched


def test_requires_configuration() -> None:
    with pytest.raises(StorageError):
        SupabaseStorage(url="", service_key="", bucket=_BUCKET)


# ---- Factory ----
def test_factory_selects_supabase(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_backend", "supabase")
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "service-role-key")
    reset_file_storage()
    try:
        assert isinstance(get_file_storage(), SupabaseStorage)
    finally:
        reset_file_storage()


def test_factory_defaults_to_memory() -> None:
    # The test environment configures STORAGE_BACKEND=memory.
    reset_file_storage()
    assert isinstance(get_file_storage(), InMemoryStorage)


# ---- Full ingestion pipeline reading from Supabase ----
def test_pipeline_processes_document_stored_in_supabase(db_session: Session) -> None:
    storage = _storage()
    user = User(email="sb@ninenine.dev", hashed_password=hash_password("password123"))
    db_session.add(user)
    db_session.flush()
    kb = KnowledgeBase(user_id=user.id, name="KB")
    db_session.add(kb)
    db_session.flush()
    doc = Document(
        knowledge_base_id=kb.id, filename="policy.txt", content_type="text/plain",
        file_extension="txt", size_bytes=100, status=ProcessingStatus.UPLOADED,
    )
    db_session.add(doc)
    db_session.flush()
    key = f"{kb.id}/{doc.id}/v1.txt"
    storage.save(key, b"Refunds are accepted within 30 days for electronics. " * 5)
    version = DocumentVersion(
        document_id=doc.id, version_number=1, is_current=True,
        storage_path=key, status=ProcessingStatus.UPLOADED,
    )
    db_session.add(version)
    db_session.commit()

    DocumentProcessingService(
        db_session,
        embedding_provider=FakeEmbeddingProvider(dimension=384),
        file_storage=storage,
        chunker=ChunkingService(chunk_size=200, chunk_overlap=40),
    ).process_version(version.id)

    repo = DocumentRepository(db_session)
    refreshed = repo.get_version(version.id)
    assert refreshed is not None
    assert refreshed.status is ProcessingStatus.COMPLETED
    assert refreshed.chunk_count >= 1
