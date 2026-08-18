"""Data access for conversations and messages (ownership-scoped)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.conversation import Conversation, Message
from app.models.enums import MessageRole


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self, *, knowledge_base_id: uuid.UUID, user_id: uuid.UUID, title: str
    ) -> Conversation:
        conv = Conversation(
            knowledge_base_id=knowledge_base_id, user_id=user_id, title=title
        )
        self._session.add(conv)
        self._session.flush()
        return conv

    def get_owned(
        self, *, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_kb(
        self, *, kb_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[Conversation]:
        stmt = (
            select(Conversation)
            .where(
                Conversation.knowledge_base_id == kb_id,
                Conversation.user_id == user_id,
            )
            .order_by(Conversation.updated_at.desc())
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_messages(self, conversation_id: uuid.UUID) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add_message(self, **kwargs) -> Message:
        message = Message(**kwargs)
        self._session.add(message)
        self._session.flush()
        return message

    def delete(self, conversation: Conversation) -> None:
        self._session.delete(conversation)

    def recent_history(
        self, conversation_id: uuid.UUID, limit_turns: int
    ) -> list[Message]:
        """Return the most recent messages (chronological) for prompt context."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit_turns * 2)
        )
        rows = list(self._session.execute(stmt).scalars().all())
        rows.reverse()
        return rows

    @staticmethod
    def role(message: Message) -> MessageRole:
        return message.role
