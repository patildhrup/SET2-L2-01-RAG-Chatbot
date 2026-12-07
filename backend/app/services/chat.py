"""Conversation orchestration and retrieval-augmented prompt construction."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from langchain_core.messages import BaseMessage

from app.core.config import Settings
from app.core.enums import ChatRole
from app.core.exceptions import NotFoundError
from app.db.repositories.chat import ChatMessageRepository, ChatSessionRepository
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.schemas.chat import ChatSessionRead
from app.services.rag import RagOrchestrationService, RagRequest

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatTurn:
    chat_session: object
    knowledge_base: object
    user_message: object
    citations: list[dict]
    prompt_messages: list[BaseMessage]
    retrieval_latency_ms: int = 0
    retrieved_chunks: int = 0
    context_sufficient: bool = True


class ChatService:
    def __init__(
        self,
        *,
        sessions: ChatSessionRepository,
        messages: ChatMessageRepository,
        knowledge_bases: KnowledgeBaseRepository,
        rag: RagOrchestrationService,
        settings: Settings,
    ) -> None:
        self._sessions = sessions
        self._messages = messages
        self._knowledge_bases = knowledge_bases
        self._rag = rag
        self._settings = settings

    def list_sessions(self, *, owner_id: str, knowledge_base_id: str, limit: int, offset: int) -> tuple[list[ChatSessionRead], int]:
        self._require_knowledge_base(knowledge_base_id, owner_id=owner_id)
        sessions = self._sessions.list(owner_id=owner_id, knowledge_base_id=knowledge_base_id, limit=limit, offset=offset)
        total = self._sessions.count(owner_id=owner_id, knowledge_base_id=knowledge_base_id)
        return [ChatSessionRead.model_validate(item) for item in sessions], total

    def create_session(self, *, owner_id: str, knowledge_base_id: str, title: str | None):
        self._require_knowledge_base(knowledge_base_id, owner_id=owner_id)
        return self._sessions.add(owner_id=owner_id, knowledge_base_id=knowledge_base_id, title=title)

    def get_session(self, session_id: str, *, owner_id: str):
        chat_session = self._sessions.get(session_id, owner_id=owner_id)
        if chat_session is None:
            raise NotFoundError("Conversation not found.")
        return chat_session

    def list_messages(self, session_id: str, *, owner_id: str):
        self.get_session(session_id, owner_id=owner_id)
        return list(self._messages.list_for_session(session_id, owner_id=owner_id))

    def delete_session(self, session_id: str, *, owner_id: str) -> None:
        chat_session = self.get_session(session_id, owner_id=owner_id)
        self._sessions.delete(chat_session)

    def begin_turn(self, *, session_id: str, owner_id: str, message: str, top_k: int | None) -> ChatTurn:
        chat_session = self.get_session(session_id, owner_id=owner_id)
        knowledge_base = self._require_knowledge_base(chat_session.knowledge_base_id, owner_id=owner_id)

        history = list(self._messages.list_for_session(session_id, owner_id=owner_id, limit=self._settings.chat_history_messages))
        prepared = self._rag.prepare(
            RagRequest(
                question=message,
                owner_id=owner_id,
                knowledge_base_id=knowledge_base.id,
                top_k=top_k,
                history=history,
            )
        )

        user_message = self._messages.add(session_id=chat_session.id, owner_id=owner_id, role=ChatRole.USER, content=prepared.question)
        if not getattr(chat_session, "title", None):
            title = prepared.question
            self._sessions.update_title(chat_session, title[:80] + ("..." if len(title) > 80 else ""))
        self._sessions.touch(chat_session)

        return ChatTurn(
            chat_session=chat_session,
            knowledge_base=knowledge_base,
            user_message=user_message,
            citations=prepared.citations,
            prompt_messages=prepared.prompt_messages,
            retrieval_latency_ms=prepared.retrieval_latency_ms,
            retrieved_chunks=len(prepared.retrieval.chunks),
            context_sufficient=prepared.context_sufficient,
        )

    def save_assistant(self, *, session_id: str, owner_id: str, content: str, citations: list[dict] | None):
        chat_session = self.get_session(session_id, owner_id=owner_id)
        message = self._messages.add(session_id=chat_session.id, owner_id=owner_id, role=ChatRole.ASSISTANT, content=content, citations=citations)
        self._sessions.touch(chat_session)
        return message

    def _require_knowledge_base(self, knowledge_base_id: str, *, owner_id: str):
        knowledge_base = self._knowledge_bases.get(knowledge_base_id, owner_id=owner_id)
        if knowledge_base is None:
            raise NotFoundError("Knowledge base not found.")
        return knowledge_base
