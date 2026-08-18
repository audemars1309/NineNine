"""Data access for KnowledgeBase entities.

Every read/write is scoped by owner (`user_id`). Callers must pass the
authenticated user's id; the repository never trusts an id in isolation, which is
what prevents one user from reaching another user's knowledge base.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase


class KnowledgeBaseRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self, *, user_id: uuid.UUID, name: str, description: str | None
    ) -> KnowledgeBase:
        kb = KnowledgeBase(user_id=user_id, name=name, description=description)
        self._session.add(kb)
        self._session.flush()
        return kb

    def get_owned(
        self, *, kb_id: uuid.UUID, user_id: uuid.UUID
    ) -> KnowledgeBase | None:
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id, KnowledgeBase.user_id == user_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_user_with_counts(
        self, user_id: uuid.UUID
    ) -> list[tuple[KnowledgeBase, int]]:
        """Return each of the user's knowledge bases with its document count."""
        stmt = (
            select(KnowledgeBase, func.count(Document.id))
            .outerjoin(Document, Document.knowledge_base_id == KnowledgeBase.id)
            .where(KnowledgeBase.user_id == user_id)
            .group_by(KnowledgeBase.id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        return [(kb, count) for kb, count in self._session.execute(stmt).all()]

    def count_documents(self, kb_id: uuid.UUID) -> int:
        stmt = select(func.count(Document.id)).where(
            Document.knowledge_base_id == kb_id
        )
        return int(self._session.execute(stmt).scalar_one())

    def delete(self, kb: KnowledgeBase) -> None:
        self._session.delete(kb)
