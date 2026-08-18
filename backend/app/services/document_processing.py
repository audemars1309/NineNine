"""Document processing pipeline.

Runs a single DocumentVersion through: extract -> normalize -> chunk -> embed ->
store chunks -> update status. The chunk insertion and status flip happen in one
transaction, so a document is NEVER marked completed if embedding or storage
failed — on any error the version/document are marked failed with a user-safe
message and no partial chunks remain.

`DocumentProcessingService` is dependency-injected (session, embedding provider,
file storage, chunker) so it is unit-testable in isolation. `run_document_processing`
is the background-task entrypoint that wires the real collaborators and its own
session.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models.document_chunk import DocumentChunk
from app.models.enums import ProcessingStatus
from app.repositories.document_repository import DocumentRepository
from app.services.chunking import ChunkingService
from app.services.embeddings import EmbeddingError, EmbeddingProvider, get_embedding_provider
from app.services.extraction import ExtractionError, extract_document
from app.services.storage import LocalFileStorage, get_file_storage

logger = get_logger("ninenine.processing")


class DocumentProcessingService:
    def __init__(
        self,
        session: Session,
        *,
        embedding_provider: EmbeddingProvider,
        file_storage: LocalFileStorage,
        chunker: ChunkingService,
    ) -> None:
        self._session = session
        self._repo = DocumentRepository(session)
        self._embeddings = embedding_provider
        self._storage = file_storage
        self._chunker = chunker

    def process_version(self, version_id: uuid.UUID) -> None:
        version = self._repo.get_version(version_id)
        if version is None:
            logger.warning("process_version: version %s not found", version_id)
            return
        document = self._repo.get(version.document_id)
        if document is None:  # pragma: no cover - defensive
            logger.warning("process_version: document for version %s missing", version_id)
            return

        # Mark processing and commit so status polling observes the transition.
        version.status = ProcessingStatus.PROCESSING
        version.error_message = None
        document.status = ProcessingStatus.PROCESSING
        document.error_message = None
        self._session.commit()

        try:
            self._run_pipeline(version_id)
        except (ExtractionError, EmbeddingError) as exc:
            self._mark_failed(version_id, str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected processing failure: %s", exc)
            self._mark_failed(version_id, "Processing failed due to an internal error.")

    def _run_pipeline(self, version_id: uuid.UUID) -> None:
        version = self._repo.get_version(version_id)
        assert version is not None
        document = self._repo.get(version.document_id)
        assert document is not None

        abs_path = self._storage.abs_path(version.storage_path)
        extraction = extract_document(abs_path, document.file_extension)

        chunks = self._chunker.chunk(extraction)
        if not chunks:
            raise ExtractionError("The document produced no usable text chunks.")

        vectors = self._embeddings.embed_texts([c.content for c in chunks])
        if len(vectors) != len(chunks):
            raise EmbeddingError("Embedding count did not match chunk count.")

        # Single transaction: replace chunks + update stats + swap current version.
        self._repo.delete_chunks_for_version(version.id)
        rows = [
            DocumentChunk(
                document_version_id=version.id,
                document_id=document.id,
                knowledge_base_id=document.knowledge_base_id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                token_estimate=chunk.token_estimate,
                page_number=chunk.page_number,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                embedding=vector,
                embedding_model=self._embeddings.model,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self._repo.add_chunks(rows)

        version.extracted_char_count = extraction.total_chars
        version.chunk_count = len(rows)
        version.embedding_model = self._embeddings.model
        version.status = ProcessingStatus.COMPLETED

        # Supersede prior versions: this becomes the sole current version. Capture
        # their storage paths for post-commit filesystem cleanup.
        superseded = [
            v for v in self._repo.list_versions(document.id) if v.id != version.id
        ]
        superseded_paths = [v.storage_path for v in superseded]
        for old in superseded:
            self._repo.delete_version(old)  # cascade removes their chunks

        version.is_current = True
        document.status = ProcessingStatus.COMPLETED
        document.error_message = None
        self._session.commit()

        # Filesystem cleanup is best-effort and outside the DB transaction.
        for path in superseded_paths:
            try:
                self._storage.delete(path)
            except Exception:  # noqa: BLE001
                logger.warning("Could not delete superseded file: %s", path)

        # The KB's content changed; drop its semantic-cache entries.
        try:
            from app.services.cache.factory import get_semantic_cache

            get_semantic_cache().invalidate(document.knowledge_base_id)
        except Exception:  # noqa: BLE001 - cache invalidation is best-effort
            logger.warning("Cache invalidation failed for kb %s", document.knowledge_base_id)

    def _mark_failed(self, version_id: uuid.UUID, message: str) -> None:
        # Discard any partial work before recording the failure.
        self._session.rollback()
        version = self._repo.get_version(version_id)
        if version is not None:
            version.status = ProcessingStatus.FAILED
            version.error_message = message
            document = self._repo.get(version.document_id)
            if document is not None:
                document.status = ProcessingStatus.FAILED
                document.error_message = message
        self._session.commit()
        logger.info("Marked version %s failed: %s", version_id, message)


def run_document_processing(version_id: uuid.UUID) -> None:
    """Background-task entrypoint: build collaborators and process one version.

    Opens its own session (independent of any request session) and swallows
    top-level errors after logging, since there is no client to return them to —
    the outcome is recorded on the document's status.
    """
    from app.db.session import get_session_factory

    session = get_session_factory()()
    try:
        try:
            provider = get_embedding_provider()
        except EmbeddingError as exc:
            # Provider misconfiguration (e.g. missing key) is a processing failure.
            _fail_without_provider(session, version_id, str(exc))
            return

        service = DocumentProcessingService(
            session,
            embedding_provider=provider,
            file_storage=get_file_storage(),
            chunker=ChunkingService(
                chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap
            ),
        )
        service.process_version(version_id)
    except Exception:  # noqa: BLE001 - background task safety net
        logger.exception("run_document_processing crashed for %s", version_id)
    finally:
        session.close()


def _fail_without_provider(
    session: Session, version_id: uuid.UUID, message: str
) -> None:
    """Mark a version failed when no embedding provider could be constructed."""
    repo = DocumentRepository(session)
    version = repo.get_version(version_id)
    if version is not None:
        version.status = ProcessingStatus.FAILED
        version.error_message = "Embeddings are not configured on the server."
        document = repo.get(version.document_id)
        if document is not None:
            document.status = ProcessingStatus.FAILED
            document.error_message = "Embeddings are not configured on the server."
    session.commit()
    logger.error("Embedding provider unavailable for %s: %s", version_id, message)
