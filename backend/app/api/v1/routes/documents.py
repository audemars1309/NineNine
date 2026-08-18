"""Document endpoints: upload, list, detail, delete, reprocess.

Uploads are validated on the backend (type + size) and processed asynchronously
via a background task; clients poll the document's status. Every document is
reached only through its owning knowledge base scoped to the authenticated user,
so a document id from the client is never sufficient on its own.
"""

from __future__ import annotations

import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.document import Document
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.schemas.common import ApiResponse
from app.schemas.document import DocumentDetail, DocumentPublic
from app.services.document_processing import run_document_processing
from app.services.document_service import (
    DocumentService,
    EmptyFileError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)

router = APIRouter(tags=["documents"])

_KB_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found."
)
_DOC_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Document not found."
)


def _load_owned_document(
    db: Session, document_id: uuid.UUID, user: User
) -> Document:
    document = DocumentRepository(db).get_owned(document_id=document_id, user_id=user.id)
    if document is None:
        raise _DOC_NOT_FOUND
    return document


def _document_public(db: Session, document: Document) -> DocumentPublic:
    current = DocumentRepository(db).get_current_version(document.id)
    return DocumentPublic.from_model(document, current)


@router.post(
    "/knowledge-bases/{kb_id}/documents",
    response_model=ApiResponse[DocumentPublic],
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    kb_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[DocumentPublic]:
    kb = KnowledgeBaseRepository(db).get_owned(kb_id=kb_id, user_id=user.id)
    if kb is None:
        raise _KB_NOT_FOUND

    data = file.file.read()

    try:
        document, version_id = DocumentService(db).create_from_upload(
            knowledge_base=kb,
            filename=file.filename or "upload",
            content_type=file.content_type or "application/octet-stream",
            data=data,
        )
    except UnsupportedFileTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
        ) from exc
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)
        ) from exc
    except EmptyFileError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    # Commit before scheduling so the background task's own session sees the row.
    db.commit()
    background_tasks.add_task(run_document_processing, version_id)

    return ApiResponse(
        message="Document uploaded and queued for processing.",
        data=_document_public(db, document),
    )


@router.get(
    "/knowledge-bases/{kb_id}/documents",
    response_model=ApiResponse[list[DocumentPublic]],
)
def list_documents(
    kb_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[list[DocumentPublic]]:
    kb = KnowledgeBaseRepository(db).get_owned(kb_id=kb_id, user_id=user.id)
    if kb is None:
        raise _KB_NOT_FOUND
    repo = DocumentRepository(db)
    documents = repo.list_for_kb(kb.id)
    data = [
        DocumentPublic.from_model(doc, repo.get_current_version(doc.id))
        for doc in documents
    ]
    return ApiResponse(message="ok", data=data)


@router.get("/documents/{document_id}", response_model=ApiResponse[DocumentDetail])
def get_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[DocumentDetail]:
    document = _load_owned_document(db, document_id, user)
    repo = DocumentRepository(db)
    current = repo.get_current_version(document.id)
    versions = repo.list_versions(document.id)
    return ApiResponse(
        message="ok",
        data=DocumentDetail.from_models(document, current, versions),
    )


@router.delete("/documents/{document_id}", response_model=ApiResponse[dict])
def delete_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    document = _load_owned_document(db, document_id, user)
    kb_id = document.knowledge_base_id
    DocumentService(db).delete(document)
    # KB content changed — drop its semantic-cache entries.
    from app.services.cache.factory import get_semantic_cache

    get_semantic_cache().invalidate(kb_id)
    return ApiResponse(message="Document deleted.", data={"id": str(document_id)})


@router.post(
    "/documents/{document_id}/reprocess", response_model=ApiResponse[DocumentPublic]
)
def reprocess_document(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[DocumentPublic]:
    document = _load_owned_document(db, document_id, user)
    version_id = DocumentService(db).reprocess(document)
    db.commit()
    background_tasks.add_task(run_document_processing, version_id)
    return ApiResponse(
        message="Document queued for reprocessing.",
        data=_document_public(db, document),
    )
