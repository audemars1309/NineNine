"""Chat application service: history assembly, orchestration wiring, persistence."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.conversation import Conversation, Message
from app.models.enums import MessageRole
from app.repositories.conversation_repository import ConversationRepository
from app.services.cache.factory import get_semantic_cache
from app.services.embeddings import get_embedding_provider
from app.services.llm import ChatMessage
from app.services.orchestrator import NineNineOrchestrator

_HISTORY_TURNS = 4


def build_orchestrator(session: Session) -> NineNineOrchestrator:
    """Wire the orchestrator with the configured providers and cache.

    The LLM provider is resolved per selected model inside the orchestrator, so
    it is not injected here.
    """
    return NineNineOrchestrator(
        session,
        embedding_provider=get_embedding_provider(),
        cache=get_semantic_cache(),
    )


class ChatService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = ConversationRepository(session)

    def history_messages(self, conversation_id) -> list[ChatMessage]:
        msgs = self._repo.recent_history(conversation_id, _HISTORY_TURNS)
        return [ChatMessage(role=m.role.value, content=m.content) for m in msgs]

    def persist_turn(
        self, conversation: Conversation, *, query: str, answer: str, analysis: dict
    ) -> Message:
        self._repo.add_message(
            conversation_id=conversation.id, role=MessageRole.USER, content=query
        )
        llm = analysis.get("llm", {})
        cost = analysis.get("cost", {})
        grounding = analysis.get("grounding", {})
        cache = analysis.get("cache", {})
        assistant = self._repo.add_message(
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=answer,
            model=llm.get("model"),
            llm_provider=llm.get("provider"),
            prompt_tokens=llm.get("prompt_tokens"),
            completion_tokens=llm.get("completion_tokens"),
            total_tokens=llm.get("total_tokens"),
            cost_usd=cost.get("actual_usd"),
            baseline_cost_usd=cost.get("baseline_usd"),
            latency_ms=analysis.get("latency_ms"),
            grounding_score=grounding.get("score"),
            cache_hit=cache.get("hit", False),
            escalated=analysis.get("escalation", {}).get("occurred", False),
            analysis=analysis,
        )
        # Name the conversation from its first question.
        if conversation.title == "New conversation":
            conversation.title = query[:60]
        self._session.flush()
        return assistant
