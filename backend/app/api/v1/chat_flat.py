"""Flat chat endpoints (not nested under knowledge bases).

Conversations are scoped to the user's active knowledge base.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Query, status
from fastapi.responses import StreamingResponse
from app.api.deps import (
    ChatServiceDep,
    CurrentUserDep,
    GenerationServiceDep,
    KnowledgeBaseRepoDep,
)
from app.db.models import KnowledgeBase
from app.schemas.chat import (
    ChatMessageListResponse,
    ChatMessageRead,
    ChatRequest,
    ChatSessionCreate,
    ChatSessionListResponse,
    ChatSessionRead,
)
from app.services.chat import ChatService, ChatTurn
from app.services.generation import GenerationService, NO_CONTEXT_ANSWER

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


def _resolve_knowledge_base(
    knowledge_base_id: str | None,
    *,
    owner_id: str,
    knowledge_bases: KnowledgeBaseRepoDep,
) -> str:
    if knowledge_base_id:
        kb = knowledge_bases.get(knowledge_base_id, owner_id=owner_id)
        if kb is None:
            from app.core.exceptions import NotFoundError
            raise NotFoundError("Knowledge base not found.")
        return knowledge_base_id
    kbs = knowledge_bases.list(owner_id=owner_id, limit=1)
    if not kbs:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("No knowledge base found. Create one first.")
    return kbs[0].id


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\n" f"data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


async def _stream_answer(
    *,
    service: ChatService,
    session,
    owner_id: str,
    turn: ChatTurn,
    generation: GenerationService,
) -> AsyncIterator[str]:
    yield _sse(
        "start",
        {
            "session_id": turn.chat_session.id,
            "user_message_id": turn.user_message.id,
            "retrieval_latency_ms": turn.retrieval_latency_ms,
            "retrieved_chunks": turn.retrieved_chunks,
        },
    )
    if turn.citations:
        yield _sse("citations", {"citations": turn.citations})

    parts: list[str] = []
    if not turn.context_sufficient:
        answer = NO_CONTEXT_ANSWER
        parts.append(answer)
        yield _sse("token", {"content": answer})
    else:
        try:
            async for text in generation.stream(messages=turn.prompt_messages):
                if text:
                    parts.append(text)
                    yield _sse("token", {"content": text})
        except asyncio.CancelledError:
            _persist_partial(service=service, session=session, owner_id=owner_id, turn=turn, content="".join(parts))
            raise
        except Exception as exc:
            logger.exception("Chat stream failed", extra={"session_id": turn.chat_session.id})
            _persist_partial(service=service, session=session, owner_id=owner_id, turn=turn, content="".join(parts))
            message = getattr(exc, "message", None) or "The assistant could not complete the response. Please try again."
            yield _sse("error", {"message": str(message)})
            return

        answer = "".join(parts).strip()
        if not answer:
            answer = NO_CONTEXT_ANSWER
    try:
        assistant = service.save_assistant(
            session_id=turn.chat_session.id,
            owner_id=owner_id,
            content=answer,
            citations=turn.citations or None,
        )
        if session is not None:
            try: session.commit()
            except Exception: pass
    except Exception:
        if session is not None:
            try: session.rollback()
            except Exception: pass
        logger.exception("Could not persist assistant message", extra={"session_id": turn.chat_session.id})
        yield _sse("error", {"message": "The answer could not be saved. Please retry."})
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
        if session is not None:
            try: session.commit()
            except Exception: pass
    except Exception:
        if session is not None:
            try: session.rollback()
            except Exception: pass
        logger.exception("Could not persist partial assistant message", extra={"session_id": turn.chat_session.id})


@router.get(
    "/history",
    response_model=ChatSessionListResponse,
    summary="List conversations in the active knowledge base",
)
def list_sessions(
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    knowledge_base_id: Annotated[str | None, Query(description="Filter by knowledge base ID")] = None,
) -> ChatSessionListResponse:
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)
    items, total = service.list_sessions(owner_id=current_user.owner_id, knowledge_base_id=kb_id, limit=limit, offset=offset)
    return ChatSessionListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/conversations",
    response_model=ChatSessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation",
)
def create_conversation(
    payload: ChatSessionCreate,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    knowledge_base_id: Annotated[str | None, Query(description="Target knowledge base ID")] = None,
) -> ChatSessionRead:
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)
    chat_session = service.create_session(owner_id=current_user.owner_id, knowledge_base_id=kb_id, title=payload.title)
    return ChatSessionRead.model_validate(chat_session)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ChatSessionRead,
    summary="Get a conversation",
)
def get_conversation(
    conversation_id: str,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    knowledge_base_id: Annotated[str | None, Query(description="Knowledge base ID")] = None,
) -> ChatSessionRead:
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)
    chat_session = service.get_session(conversation_id, owner_id=current_user.owner_id)
    if chat_session.knowledge_base_id != kb_id:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Conversation not found.")
    return ChatSessionRead.model_validate(chat_session)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ChatMessageListResponse,
    summary="Read a conversation's messages",
)
def list_messages(
    conversation_id: str,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    knowledge_base_id: Annotated[str | None, Query(description="Knowledge base ID")] = None,
) -> ChatMessageListResponse:
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)
    messages = service.list_messages(conversation_id, owner_id=current_user.owner_id)
    return ChatMessageListResponse(items=[ChatMessageRead.model_validate(item) for item in messages])


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation",
)
def delete_conversation(
    conversation_id: str,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
) -> None:
    service.delete_session(conversation_id, owner_id=current_user.owner_id)
    return None


@router.post(
    "",
    summary="Send a message and get a non-streaming response",
    response_model=ChatMessageRead,
)
def send_message_sync(
    payload: ChatRequest,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    generation: GenerationServiceDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    knowledge_base_id: Annotated[str | None, Query(description="Target knowledge base ID")] = None,
):
    """Non-streaming chat endpoint for simple request/response."""
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)

    turn = service.begin_turn(
        session_id=payload.conversation_id,
        owner_id=current_user.owner_id,
        message=payload.message,
        top_k=payload.top_k,
    )

    result = asyncio.run(generation.generate(messages=turn.prompt_messages))

    answer = result.content or NO_CONTEXT_ANSWER
    assistant = service.save_assistant(
        session_id=turn.chat_session.id,
        owner_id=current_user.owner_id,
        content=answer,
        citations=turn.citations or None,
    )
    return ChatMessageRead.model_validate(assistant)


@router.post(
    "/stream",
    summary="Send a message and stream the answer over SSE",
    response_class=StreamingResponse,
)
def send_message_stream(
    payload: ChatRequest,
    current_user: CurrentUserDep,
    service: ChatServiceDep,
    generation: GenerationServiceDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    knowledge_base_id: Annotated[str | None, Query(description="Target knowledge base ID")] = None,
) -> StreamingResponse:
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)

    turn = service.begin_turn(
        session_id=payload.conversation_id,
        owner_id=current_user.owner_id,
        message=payload.message,
        top_k=payload.top_k,
    )

    return StreamingResponse(
        _stream_answer(
            service=service,
            session=None,
            owner_id=current_user.owner_id,
            turn=turn,
            generation=generation,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )