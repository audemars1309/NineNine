"""Chat endpoints: conversations + query (non-streaming and SSE streaming)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.conversation import Conversation
from app.models.user import User
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.schemas.chat import (
    ConversationCreate,
    ConversationDetail,
    ConversationPublic,
    MessagePublic,
    QueryRequest,
    QueryResponse,
)
from app.schemas.common import ApiResponse
from app.services.chat_service import ChatService, build_orchestrator
from app.services.llm.base import LLMError

logger = get_logger("ninenine.chat")

router = APIRouter(tags=["chat"])


def _json_default(obj: object) -> object:
    """JSON fallback for values the default encoder can't handle (e.g. numpy
    scalars/arrays) so a stray value never breaks the event stream."""
    if hasattr(obj, "item"):  # numpy scalar
        return obj.item()
    if hasattr(obj, "tolist"):  # numpy array
        return obj.tolist()
    return str(obj)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, default=_json_default)}\n\n"

_KB_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Knowledge base not found.")
_CONV_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found.")


def _owned_conversation(db: Session, conversation_id: uuid.UUID, user: User) -> Conversation:
    conv = ConversationRepository(db).get_owned(
        conversation_id=conversation_id, user_id=user.id
    )
    if conv is None:
        raise _CONV_NOT_FOUND
    return conv


@router.post(
    "/knowledge-bases/{kb_id}/conversations",
    response_model=ApiResponse[ConversationPublic],
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    kb_id: uuid.UUID,
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[ConversationPublic]:
    if KnowledgeBaseRepository(db).get_owned(kb_id=kb_id, user_id=user.id) is None:
        raise _KB_NOT_FOUND
    conv = ConversationRepository(db).create(
        knowledge_base_id=kb_id,
        user_id=user.id,
        title=payload.title or "New conversation",
    )
    return ApiResponse(message="Conversation created.", data=ConversationPublic.from_model(conv))


@router.get(
    "/knowledge-bases/{kb_id}/conversations",
    response_model=ApiResponse[list[ConversationPublic]],
)
def list_conversations(
    kb_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[list[ConversationPublic]]:
    if KnowledgeBaseRepository(db).get_owned(kb_id=kb_id, user_id=user.id) is None:
        raise _KB_NOT_FOUND
    convs = ConversationRepository(db).list_for_kb(kb_id=kb_id, user_id=user.id)
    return ApiResponse(message="ok", data=[ConversationPublic.from_model(c) for c in convs])


@router.get("/conversations/{conversation_id}", response_model=ApiResponse[ConversationDetail])
def get_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[ConversationDetail]:
    conv = _owned_conversation(db, conversation_id, user)
    messages = ConversationRepository(db).list_messages(conv.id)
    detail = ConversationDetail(
        **ConversationPublic.from_model(conv).model_dump(),
        messages=[MessagePublic.model_validate(m) for m in messages],
    )
    return ApiResponse(message="ok", data=detail)


@router.delete("/conversations/{conversation_id}", response_model=ApiResponse[dict])
def delete_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    conv = _owned_conversation(db, conversation_id, user)
    ConversationRepository(db).delete(conv)
    return ApiResponse(message="Conversation deleted.", data={"id": str(conversation_id)})


@router.post("/conversations/{conversation_id}/query", response_model=ApiResponse[QueryResponse])
def query(
    conversation_id: uuid.UUID,
    payload: QueryRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[QueryResponse]:
    """Non-streaming query: runs the full pipeline and returns answer + analysis."""
    conv = _owned_conversation(db, conversation_id, user)
    chat = ChatService(db)
    orchestrator = build_orchestrator(db)

    final: dict | None = None
    try:
        for event in orchestrator.stream(
            kb_id=conv.knowledge_base_id,
            query=payload.query,
            history=chat.history_messages(conv.id),
            user_id=user.id,
        ):
            if event.get("event_type") == "final":
                final = event
    except LLMError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    if final is None:  # pragma: no cover - defensive
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "No answer produced.")

    assistant = chat.persist_turn(
        conv, query=payload.query, answer=final["answer"], analysis=final["analysis"]
    )
    return ApiResponse(
        message="ok",
        data=QueryResponse(
            message_id=assistant.id, answer=final["answer"], analysis=final["analysis"]
        ),
    )


@router.post("/conversations/{conversation_id}/stream")
def stream_query(
    conversation_id: uuid.UUID,
    payload: QueryRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Streaming query: emits real execution events + token deltas as SSE."""
    conv = _owned_conversation(db, conversation_id, user)
    chat = ChatService(db)
    orchestrator = build_orchestrator(db)
    history = chat.history_messages(conv.id)

    def sse() -> Iterator[str]:
        final: dict | None = None
        try:
            for event in orchestrator.stream(
                kb_id=conv.knowledge_base_id, query=payload.query, history=history,
                user_id=user.id,
            ):
                if event.get("event_type") == "final":
                    final = event
                yield _sse(event)
            if final is not None:
                assistant = chat.persist_turn(
                    conv, query=payload.query, answer=final["answer"], analysis=final["analysis"]
                )
                db.commit()
                yield _sse({"event_type": "persisted", "message_id": str(assistant.id)})
        except LLMError as exc:
            yield _sse({"event_type": "error", "message": str(exc)})
        except Exception:  # noqa: BLE001 - always emit a terminal event; never hang the client
            logger.exception("chat stream failed")
            db.rollback()
            yield _sse({"event_type": "error", "message": "An internal error occurred while answering."})

    return StreamingResponse(
        sse(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
