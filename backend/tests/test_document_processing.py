"""Unit tests for the document processing service (atomicity + status)."""

from __future__ import annotations

from pathlib import Path

from app.core.security import hash_password
from app.models.document import Document, DocumentVersion
from app.models.enums import ProcessingStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.services.chunking import ChunkingService
from app.services.document_processing import DocumentProcessingService
from app.services.embeddings.base import EmbeddingError
from app.services.embeddings.fake_provider import FakeEmbeddingProvider
from app.services.storage import LocalFileStorage
from sqlalchemy.orm import Session


class _FailingProvider:
    model = "failing"
    dimension = 384

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingError("embedding backend unavailable")


def _seed_version(session: Session, storage: LocalFileStorage, text: bytes) -> DocumentVersion:
    user = User(email="proc@ninenine.dev", hashed_password=hash_password("password123"))
    session.add(user)
    session.flush()
    kb = KnowledgeBase(user_id=user.id, name="KB")
    session.add(kb)
    session.flush()
    doc = Document(
        knowledge_base_id=kb.id,
        filename="doc.txt",
        content_type="text/plain",
        file_extension="txt",
        size_bytes=len(text),
        status=ProcessingStatus.UPLOADED,
    )
    session.add(doc)
    session.flush()
    key = f"{kb.id}/{doc.id}/v1.txt"
    storage.save(key, text)
    version = DocumentVersion(
        document_id=doc.id,
        version_number=1,
        is_current=True,
        storage_path=key,
        status=ProcessingStatus.UPLOADED,
    )
    session.add(version)
    session.commit()
    return version


def _service(session: Session, storage: LocalFileStorage, provider) -> DocumentProcessingService:
    return DocumentProcessingService(
        session,
        embedding_provider=provider,
        file_storage=storage,
        chunker=ChunkingService(chunk_size=200, chunk_overlap=40),
    )


def test_success_stores_chunks_and_marks_completed(
    db_session: Session, tmp_path: Path
) -> None:
    storage = LocalFileStorage(str(tmp_path))
    version = _seed_version(db_session, storage, b"Return policy: 30 days. " * 40)

    _service(db_session, storage, FakeEmbeddingProvider(dimension=384)).process_version(
        version.id
    )

    repo = DocumentRepository(db_session)
    refreshed = repo.get_version(version.id)
    assert refreshed is not None
    assert refreshed.status is ProcessingStatus.COMPLETED
    assert refreshed.chunk_count >= 1
    assert refreshed.is_current is True
    assert refreshed.embedding_model == "fake-deterministic"
    assert repo.count_chunks_for_version(version.id) == refreshed.chunk_count


def test_embedding_failure_marks_failed_with_no_partial_chunks(
    db_session: Session, tmp_path: Path
) -> None:
    storage = LocalFileStorage(str(tmp_path))
    version = _seed_version(db_session, storage, b"Return policy: 30 days. " * 40)

    _service(db_session, storage, _FailingProvider()).process_version(version.id)

    repo = DocumentRepository(db_session)
    refreshed = repo.get_version(version.id)
    assert refreshed is not None
    assert refreshed.status is ProcessingStatus.FAILED
    assert refreshed.error_message
    # Critical: no chunks were left behind, and it was never marked completed.
    assert repo.count_chunks_for_version(version.id) == 0
    document = repo.get(refreshed.document_id)
    assert document is not None
    assert document.status is ProcessingStatus.FAILED
