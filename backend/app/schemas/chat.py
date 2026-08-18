"""Chat request/response schemas."""

from __future__ import annotations

import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.conversation import Conversation
from app.models.enums import MessageRole


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=300)


class ConversationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    title: str
    created_at: dt.datetime
    updated_at: dt.datetime

    @classmethod
    def from_model(cls, conv: Conversation) -> ConversationPublic:
        return cls.model_validate(conv)


class MessagePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: MessageRole
    content: str
    model: str | None = None
    total_tokens: int | None = None
    cost_usd: float | None = None
    grounding_score: float | None = None
    cache_hit: bool | None = None
    analysis: dict | None = None
    created_at: dt.datetime


class ConversationDetail(ConversationPublic):
    messages: list[MessagePublic]


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)


class QueryResponse(BaseModel):
    message_id: uuid.UUID
    answer: str
    analysis: dict
