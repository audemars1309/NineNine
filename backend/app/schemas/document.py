"""Document request/response schemas."""

from __future__ import annotations

import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict

from app.models.document import Document, DocumentVersion
from app.models.enums import ProcessingStatus


class DocumentVersionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    is_current: bool
    status: ProcessingStatus
    extracted_char_count: int
    chunk_count: int
    embedding_model: str | None
    error_message: str | None
    created_at: dt.datetime


class DocumentPublic(BaseModel):
    """Document summary as shown in lists and detail views.

    `chunk_count` / `embedding_model` reflect the current version so the UI can
    show real ingestion results, not fabricated progress.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    filename: str
    content_type: str
    file_extension: str
    size_bytes: int
    status: ProcessingStatus
    error_message: str | None
    chunk_count: int
    embedding_model: str | None
    created_at: dt.datetime
    updated_at: dt.datetime

    @classmethod
    def from_model(
        cls, document: Document, current_version: DocumentVersion | None
    ) -> DocumentPublic:
        return cls(
            id=document.id,
            knowledge_base_id=document.knowledge_base_id,
            filename=document.filename,
            content_type=document.content_type,
            file_extension=document.file_extension,
            size_bytes=document.size_bytes,
            status=document.status,
            error_message=document.error_message,
            chunk_count=current_version.chunk_count if current_version else 0,
            embedding_model=current_version.embedding_model if current_version else None,
            created_at=document.created_at,
            updated_at=document.updated_at,
        )


class DocumentDetail(DocumentPublic):
    """Detail view: document summary plus its version history."""

    versions: list[DocumentVersionPublic]

    @classmethod
    def from_models(
        cls,
        document: Document,
        current_version: DocumentVersion | None,
        versions: list[DocumentVersion],
    ) -> DocumentDetail:
        base = DocumentPublic.from_model(document, current_version)
        return cls(
            **base.model_dump(),
            versions=[DocumentVersionPublic.model_validate(v) for v in versions],
        )
