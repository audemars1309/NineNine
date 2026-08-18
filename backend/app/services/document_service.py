"""Document application service.

Coordinates validation, file storage, and version bookkeeping for uploads,
reprocessing, and deletion. The heavy ingestion pipeline itself lives in
document_processing and runs as a background task; this service prepares the
persistent state and returns the version id to schedule.
"""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models.document import Document
from app.models.enums import ProcessingStatus
from app.models.knowledge_base import KnowledgeBase
from app.repositories.document_repository import DocumentRepository
from app.services.extraction import SUPPORTED_EXTENSIONS
from app.services.storage import LocalFileStorage, get_file_storage

logger = get_logger("ninenine.documents")


class DocumentValidationError(Exception):
    """Base class for upload validation failures."""


class UnsupportedFileTypeError(DocumentValidationError):
    pass


class FileTooLargeError(DocumentValidationError):
    pass


class EmptyFileError(DocumentValidationError):
    pass


def validate_upload(*, filename: str, size_bytes: int) -> str:
    """Validate an upload and return the normalized (lowercase, no-dot) extension.

    Backend-authoritative: never relies on client-side checks.
    """
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileTypeError(
            f"Unsupported file type. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )
    if size_bytes <= 0:
        raise EmptyFileError("The uploaded file is empty.")
    if size_bytes > settings.max_upload_size_bytes:
        raise FileTooLargeError(
            f"File exceeds the {settings.max_upload_size_mb} MB limit."
        )
    return ext


class DocumentService:
    def __init__(self, session: Session, storage: LocalFileStorage | None = None) -> None:
        self._session = session
        self._repo = DocumentRepository(session)
        self._storage = storage or get_file_storage()

    def create_from_upload(
        self,
        *,
        knowledge_base: KnowledgeBase,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> tuple[Document, uuid.UUID]:
        """Persist a new document + its first version and store the bytes.

        Returns the document and the version id to schedule for processing.
        """
        extension = validate_upload(filename=filename, size_bytes=len(data))

        document = self._repo.create(
            knowledge_base_id=knowledge_base.id,
            filename=filename,
            content_type=content_type or "application/octet-stream",
            file_extension=extension,
            size_bytes=len(data),
        )

        version_id = uuid.uuid4()
        storage_key = self._storage_key(
            knowledge_base.id, document.id, version_id, extension
        )
        self._storage.save(storage_key, data)

        version = self._repo.create_version(
            document_id=document.id,
            version_id=version_id,
            version_number=1,
            storage_path=storage_key,
            checksum_sha256=_sha256(data),
        )
        # The first version is the current one from the outset so there is always
        # a version to display; processing flips it to completed/failed.
        version.is_current = True
        self._session.flush()
        return document, version.id

    def reprocess(self, document: Document) -> uuid.UUID:
        """Create a new version from the current file bytes and return its id.

        The existing current version stays intact until the new one succeeds, so
        a failed reprocess never loses a good result.
        """
        source = self._repo.get_current_version(document.id)
        if source is None:
            versions = self._repo.list_versions(document.id)
            source = versions[-1] if versions else None
        if source is None:
            raise DocumentValidationError("No stored file is available to reprocess.")

        data = self._storage.read(source.storage_path)

        version_id = uuid.uuid4()
        storage_key = self._storage_key(
            document.knowledge_base_id, document.id, version_id, document.file_extension
        )
        self._storage.save(storage_key, data)

        version = self._repo.create_version(
            document_id=document.id,
            version_id=version_id,
            version_number=self._repo.next_version_number(document.id),
            storage_path=storage_key,
            checksum_sha256=_sha256(data),
        )
        document.status = ProcessingStatus.UPLOADED
        document.error_message = None
        self._session.flush()
        return version.id

    def delete(self, document: Document) -> None:
        """Delete a document, its versions/chunks (DB cascade), and its files."""
        kb_id = document.knowledge_base_id
        doc_id = document.id
        self._repo.delete(document)
        self._session.flush()
        # Best-effort filesystem cleanup after the row is gone.
        self._storage.delete_prefix(f"{kb_id}/{doc_id}")

    @staticmethod
    def _storage_key(
        kb_id: uuid.UUID, doc_id: uuid.UUID, version_id: uuid.UUID, extension: str
    ) -> str:
        return f"{kb_id}/{doc_id}/{version_id}.{extension}"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
