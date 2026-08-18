"""DocumentChunk model.

A chunk is a contiguous slice of a document version's normalized text together
with its embedding. The denormalized document_id and knowledge_base_id let
retrieval (Phase 3) and the future 3D knowledge map scope and join efficiently
without walking the version->document->kb chain. Positional metadata
(chunk_index, page_number, char offsets) is retained to support citation
generation later.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.config import settings
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import EmbeddingVector

if TYPE_CHECKING:
    from app.models.document import DocumentVersion


class DocumentChunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "document_chunks"

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # Denormalized ancestors for efficient scoped queries / joins.
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Source location (best-effort; supports future citations).
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)

    # Dimension is fixed by the configured embedding model. Changing the model's
    # dimension requires a new migration.
    embedding: Mapped[list[float]] = mapped_column(
        EmbeddingVector(settings.embedding_dim), nullable=False
    )
    embedding_model: Mapped[str] = mapped_column(String(200), nullable=False)

    version: Mapped[DocumentVersion] = relationship(back_populates="chunks")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<DocumentChunk id={self.id} doc={self.document_id} idx={self.chunk_index}>"
