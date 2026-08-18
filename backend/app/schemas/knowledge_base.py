"""Knowledge base request/response schemas."""

from __future__ import annotations

import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.knowledge_base import KnowledgeBase


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class KnowledgeBasePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    document_count: int
    created_at: dt.datetime
    updated_at: dt.datetime

    @classmethod
    def from_model(cls, kb: KnowledgeBase, document_count: int) -> KnowledgeBasePublic:
        return cls(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            document_count=document_count,
            created_at=kb.created_at,
            updated_at=kb.updated_at,
        )
