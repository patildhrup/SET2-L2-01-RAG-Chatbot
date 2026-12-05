"""Conversation endpoints and Server-Sent Events chat streaming."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Query, status
from fastapi.responses import StreamingResponse
from langchain_core.language_models import BaseChatModel

from app.api.deps import (
    ChatModelDep,
    ChatServiceDep,
    CurrentUserDep,
    DbSession,
)
from app.schemas.chat import (
    ChatMessageListResponse,
    ChatMessageRead,
    ChatRequest,
    ChatSessionCreate,
    ChatSessionListResponse,
    ChatSessionRead,
)
from app.services.chat import ChatService, ChatTurn

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


def _sse(event: str, data: dict[str, Any]) -> str:
    return (
        f"event: {event}\n"
        f"data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
    )


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    if content is None:
        return ""
    return str(content)


async def _stream_answer(
    *,
    service: ChatService,
    session,
    owner_id: str,
    turn: ChatTurn,
    model: BaseChatModel,
) -> AsyncIterator[str]:
    yield _sse(
        "start",
        {
            "session_id": turn.chat_session.id,
            "user_message_id": turn.user_message.id,
        },
    )
    if turn.citations:
        yield _sse("citations", {"citations": turn.citations})

    parts: list[str] = []
    try:
        async for chunk in model.astream(turn.prompt_messages):
            text = _content_text(getattr(chunk, "content", ""))
            if text:
                parts.append(text)
                yield _sse("token", {"content": text})
    except asyncio.CancelledError:
        # Client disconnected. Persist whatever was generated with a fresh
        # transaction so the conversation history remains useful.
        _persist_partial(
            service=service,
            session=session,
            owner_id=owner_id,
            turn=turn,
            content="".join(parts),
        )
        raise
    except Exception:
        logger.exception(
            "Chat stream failed",
            extra={"session_id": turn.chat_session.id},
        )
        _persist_partial(
            service=service,
            session=session,
            owner_id=owner_id,
            turn=turn,
            content="".join(parts),
        )
        yield _sse(
            "error",
            {
                "message": (
                    "The assistant could not complete the response. "
                    "Please try again."
                )
            },
        )
        return

    answer = "".join(parts).strip()
    if not answer:
        answer = (
            "I could not generate an answer from the available documents."
        )
    try:
        assistant = service.save_assistant(
            session_id=turn.chat_session.id,
            owner_id=owner_id,
            content=answer,
            citations=turn.citations or None,
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.exception(
            "Could not persist assistant message",
            extra={"session_id": turn.chat_session.id},
        )
        yield _sse(
            "error",
            {"message": "The answer could not be saved. Please retry."},
        )
        return

    yield _sse(
        "done",
        {
            "session_id": turn.chat_session.id,
            "message_id": assistant.id,
            "content": answer,
            "citations": turn.citations,
        },
    )


def _persist_partial(
    *,
    service: ChatService,
    session,
    owner_id: str,
    turn: ChatTurn,
    content: str,
) -> None:
    if not content.strip():
        return
    try:
        service.save_assistant(
            session_id=turn.chat_session.id,
            owner_id=owner_id,
            content=content,
            citations=turn.citations or None,
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.exception(
            "Could not persist partial assistant message",
            extra={"session_id": turn.chat_session.id},
        )


@router.get(
    "/knowledge-bases/{knowledge_base_id}/chat/sessions",
    response_model=ChatSessionListResponse,
    summary="List conversations in a knowledge base",
)
def list_sessions(
    knowledge_base_id: str,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ChatSessionListResponse:
    items, total = service.list_sessions(
        owner_id=current_user.owner_id,
        knowledge_base_id=knowledge_base_id,
        limit=limit,
        offset=offset,
    )
    return ChatSessionListResponse(
        items=items, total=total, limit=limit, offset=offset
    )


@router.post(
    "/knowledge-bases/{knowledge_base_id}/chat/sessions",
    response_model=ChatSessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation",
)
def create_session(
    knowledge_base_id: str,
    payload: ChatSessionCreate,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    session: DbSession,
) -> ChatSessionRead:
    chat_session = service.create_session(
        owner_id=current_user.owner_id,
        knowledge_base_id=knowledge_base_id,
        title=payload.title,
    )
    session.commit()
    return ChatSessionRead.model_validate(chat_session)


@router.get(
    "/chat/sessions/{session_id}/messages",
    response_model=ChatMessageListResponse,
    summary="Read a conversation's messages",
)
def list_messages(
    session_id: str,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
) -> ChatMessageListResponse:
    messages = service.list_messages(
        session_id, owner_id=current_user.owner_id
    )
    return ChatMessageListResponse(
        items=[ChatMessageRead.model_validate(item) for item in messages]
    )


@router.delete(
    "/chat/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation",
)
def delete_session(
    session_id: str,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    session: DbSession,
) -> None:
    service.delete_session(session_id, owner_id=current_user.owner_id)
    session.commit()
    return None


@router.post(
    "/chat/sessions/{session_id}/messages",
    summary="Send a message and stream the answer over SSE",
    response_class=StreamingResponse,
)
def send_message(
    session_id: str,
    payload: ChatRequest,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    model: ChatModelDep,
    session: DbSession,
) -> StreamingResponse:
    turn = service.begin_turn(
        session_id=session_id,
        owner_id=current_user.owner_id,
        message=payload.message,
        top_k=payload.top_k,
    )
    # Persist the user turn before streaming starts; the client can retry or
    # reload history even if the network drops mid-answer.
    session.commit()

    return StreamingResponse(
        _stream_answer(
            service=service,
            session=session,
            owner_id=current_user.owner_id,
            turn=turn,
            model=model,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
