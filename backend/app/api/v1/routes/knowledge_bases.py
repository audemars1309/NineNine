"""Knowledge base endpoints.

Every operation is scoped to the authenticated user. A knowledge base that
exists but belongs to someone else returns 404 (not 403), so the API does not
leak the existence of other users' resources.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.schemas.common import ApiResponse
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBasePublic,
    KnowledgeBaseUpdate,
)

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])

_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found."
)


@router.post(
    "", response_model=ApiResponse[KnowledgeBasePublic], status_code=status.HTTP_201_CREATED
)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[KnowledgeBasePublic]:
    kb = KnowledgeBaseRepository(db).create(
        user_id=user.id, name=payload.name, description=payload.description
    )
    return ApiResponse(
        message="Knowledge base created.",
        data=KnowledgeBasePublic.from_model(kb, document_count=0),
    )


@router.get("", response_model=ApiResponse[list[KnowledgeBasePublic]])
def list_knowledge_bases(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[list[KnowledgeBasePublic]]:
    rows = KnowledgeBaseRepository(db).list_for_user_with_counts(user.id)
    return ApiResponse(
        message="ok",
        data=[KnowledgeBasePublic.from_model(kb, count) for kb, count in rows],
    )


@router.get("/{kb_id}", response_model=ApiResponse[KnowledgeBasePublic])
def get_knowledge_base(
    kb_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[KnowledgeBasePublic]:
    repo = KnowledgeBaseRepository(db)
    kb = repo.get_owned(kb_id=kb_id, user_id=user.id)
    if kb is None:
        raise _NOT_FOUND
    count = repo.count_documents(kb.id)
    return ApiResponse(message="ok", data=KnowledgeBasePublic.from_model(kb, count))


@router.patch("/{kb_id}", response_model=ApiResponse[KnowledgeBasePublic])
def update_knowledge_base(
    kb_id: uuid.UUID,
    payload: KnowledgeBaseUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[KnowledgeBasePublic]:
    repo = KnowledgeBaseRepository(db)
    kb = repo.get_owned(kb_id=kb_id, user_id=user.id)
    if kb is None:
        raise _NOT_FOUND
    if payload.name is not None:
        kb.name = payload.name
    if payload.description is not None:
        kb.description = payload.description
    db.flush()
    count = repo.count_documents(kb.id)
    return ApiResponse(
        message="Knowledge base updated.",
        data=KnowledgeBasePublic.from_model(kb, count),
    )


@router.delete("/{kb_id}", response_model=ApiResponse[dict])
def delete_knowledge_base(
    kb_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    repo = KnowledgeBaseRepository(db)
    kb = repo.get_owned(kb_id=kb_id, user_id=user.id)
    if kb is None:
        raise _NOT_FOUND
    repo.delete(kb)
    return ApiResponse(message="Knowledge base deleted.", data={"id": str(kb_id)})
