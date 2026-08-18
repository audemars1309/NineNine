"""Data access for Document, DocumentVersion, and DocumentChunk entities.

Document ownership is enforced by joining to the owning knowledge base and
filtering on the owner's user id — an id supplied by the client is never
sufficient on its own to reach a document.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentVersion
from app.models.document_chunk import DocumentChunk
from app.models.enums import ProcessingStatus
from app.models.knowledge_base import KnowledgeBase


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # ---- Documents ----
    def create(
        self,
        *,
        knowledge_base_id: uuid.UUID,
        filename: str,
        content_type: str,
        file_extension: str,
        size_bytes: int,
    ) -> Document:
        doc = Document(
            knowledge_base_id=knowledge_base_id,
            filename=filename,
            content_type=content_type,
            file_extension=file_extension,
            size_bytes=size_bytes,
            status=ProcessingStatus.UPLOADED,
        )
        self._session.add(doc)
        self._session.flush()
        return doc

    def get(self, document_id: uuid.UUID) -> Document | None:
        return self._session.get(Document, document_id)

    def get_owned(
        self, *, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> Document | None:
        stmt = (
            select(Document)
            .join(KnowledgeBase, Document.knowledge_base_id == KnowledgeBase.id)
            .where(Document.id == document_id, KnowledgeBase.user_id == user_id)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_kb(self, kb_id: uuid.UUID) -> list[Document]:
        stmt = (
            select(Document)
            .where(Document.knowledge_base_id == kb_id)
            .order_by(Document.created_at.desc())
        )
        return list(self._session.execute(stmt).scalars().all())

    def delete(self, document: Document) -> None:
        self._session.delete(document)

    # ---- Versions ----
    def next_version_number(self, document_id: uuid.UUID) -> int:
        stmt = select(func.max(DocumentVersion.version_number)).where(
            DocumentVersion.document_id == document_id
        )
        current_max = self._session.execute(stmt).scalar_one_or_none()
        return (current_max or 0) + 1

    def create_version(
        self,
        *,
        document_id: uuid.UUID,
        version_number: int,
        storage_path: str,
        checksum_sha256: str | None,
        version_id: uuid.UUID | None = None,
    ) -> DocumentVersion:
        # An explicit id lets the caller derive the storage key before insert.
        version = DocumentVersion(
            document_id=document_id,
            version_number=version_number,
            is_current=False,
            storage_path=storage_path,
            checksum_sha256=checksum_sha256,
            status=ProcessingStatus.UPLOADED,
        )
        if version_id is not None:
            version.id = version_id
        self._session.add(version)
        self._session.flush()
        return version

    def get_version(self, version_id: uuid.UUID) -> DocumentVersion | None:
        return self._session.get(DocumentVersion, version_id)

    def get_current_version(self, document_id: uuid.UUID) -> DocumentVersion | None:
        stmt = select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.is_current.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_versions(self, document_id: uuid.UUID) -> list[DocumentVersion]:
        stmt = (
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number)
        )
        return list(self._session.execute(stmt).scalars().all())

    def delete_version(self, version: DocumentVersion) -> None:
        self._session.delete(version)

    # ---- Chunks ----
    def add_chunks(self, chunks: list[DocumentChunk]) -> None:
        self._session.add_all(chunks)
        self._session.flush()

    def delete_chunks_for_version(self, version_id: uuid.UUID) -> None:
        self._session.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_version_id == version_id
            )
        )

    def count_chunks_for_version(self, version_id: uuid.UUID) -> int:
        stmt = select(func.count(DocumentChunk.id)).where(
            DocumentChunk.document_version_id == version_id
        )
        return int(self._session.execute(stmt).scalar_one())

    def list_chunks_for_version(self, version_id: uuid.UUID) -> list[DocumentChunk]:
        stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_current_chunks_for_kb(self, kb_id: uuid.UUID) -> list[DocumentChunk]:
        """All chunks belonging to the KB's current, completed document versions.

        This is the retrievable corpus for a knowledge base.
        """
        stmt = (
            select(DocumentChunk)
            .join(
                DocumentVersion,
                DocumentVersion.id == DocumentChunk.document_version_id,
            )
            .where(
                DocumentChunk.knowledge_base_id == kb_id,
                DocumentVersion.is_current.is_(True),
                DocumentVersion.status == ProcessingStatus.COMPLETED,
            )
        )
        return list(self._session.execute(stmt).scalars().all())

    def current_version_signature(self, kb_id: uuid.UUID) -> str:
        """A stable signature of the KB's current content (for cache validity).

        Changes whenever documents are added, reprocessed, or removed — so cache
        entries tagged with an old signature are transparently invalidated.
        """
        import hashlib

        stmt = (
            select(DocumentVersion.id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(
                Document.knowledge_base_id == kb_id,
                DocumentVersion.is_current.is_(True),
                DocumentVersion.status == ProcessingStatus.COMPLETED,
            )
            .order_by(DocumentVersion.id)
        )
        ids = [str(v) for v in self._session.execute(stmt).scalars().all()]
        return hashlib.sha256("|".join(ids).encode()).hexdigest()[:16]
