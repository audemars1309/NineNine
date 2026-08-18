"""WebSocket observability channel.

Streams the real orchestrator execution events (the same ordered trace the 3D
pipeline renders) for one query over a WebSocket. This is an OBSERVABILITY
channel, never a dependency of AI execution: the query runs in a background
thread with its own DB session, so if the client disconnects mid-stream the
pipeline still completes and the answer is persisted.

Authenticated via a `token` query parameter (browsers cannot set Authorization
headers on WebSocket handshakes).
"""

from __future__ import annotations

import asyncio
import threading
import uuid

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.logging import get_logger
from app.core.security import decode_access_token
from app.db.session import get_session_factory
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.user_repository import UserRepository
from app.services.chat_service import ChatService, build_orchestrator
from app.services.llm.base import LLMError

logger = get_logger("ninenine.ws")

router = APIRouter()


def _authenticate(token: str) -> uuid.UUID | None:
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        return None
    session = get_session_factory()()
    try:
        user = UserRepository(session).get_by_id(user_id)
        return user.id if user and user.is_active else None
    finally:
        session.close()


@router.websocket("/ws/query")
async def ws_query(websocket: WebSocket, token: str = Query(default="")) -> None:
    user_id = _authenticate(token)
    if user_id is None:
        await websocket.close(code=1008)  # policy violation
        return
    await websocket.accept()

    try:
        message = await websocket.receive_json()
    except (WebSocketDisconnect, ValueError):
        await websocket.close()
        return

    conversation_id = message.get("conversation_id")
    query = (message.get("query") or "").strip()
    if not conversation_id or not query:
        await websocket.send_json({"event_type": "error", "message": "conversation_id and query are required."})
        await websocket.close()
        return

    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def worker() -> None:
        session = get_session_factory()()

        def emit(event: dict) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, event)

        try:
            conv = ConversationRepository(session).get_owned(
                conversation_id=uuid.UUID(str(conversation_id)), user_id=user_id
            )
            if conv is None:
                emit({"event_type": "error", "message": "Conversation not found."})
                return
            chat = ChatService(session)
            orchestrator = build_orchestrator(session)
            history = chat.history_messages(conv.id)
            final: dict | None = None
            for event in orchestrator.stream(
                kb_id=conv.knowledge_base_id, query=query, history=history, user_id=user_id
            ):
                if event.get("event_type") == "final":
                    final = event
                emit(event)
            # Persist regardless of whether the client is still listening.
            if final is not None:
                row = chat.persist_turn(
                    conv, query=query, answer=final["answer"], analysis=final["analysis"]
                )
                session.commit()
                emit({"event_type": "persisted", "message_id": str(row.id)})
        except LLMError as exc:
            emit({"event_type": "error", "message": str(exc)})
        except Exception:  # noqa: BLE001 - background worker safety net
            logger.exception("WebSocket query worker failed")
            emit({"event_type": "error", "message": "An internal error occurred."})
        finally:
            emit({"event_type": "__done__"})
            session.close()

    threading.Thread(target=worker, daemon=True).start()

    try:
        while True:
            event = await queue.get()
            if event.get("event_type") == "__done__":
                break
            await websocket.send_json(event)
    except WebSocketDisconnect:
        # Client left; the worker thread keeps running and persists the answer.
        logger.info("WebSocket client disconnected; query continues in background.")
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass
