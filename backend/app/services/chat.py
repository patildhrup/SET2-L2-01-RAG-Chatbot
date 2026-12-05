"""Conversation orchestration and retrieval-augmented prompt construction."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)

from app.core.config import Settings
from app.core.enums import ChatRole
from app.core.exceptions import NotFoundError
from app.db.models import ChatMessage, ChatSession, KnowledgeBase
from app.db.repositories.chat import (
    ChatMessageRepository,
    ChatSessionRepository,
)
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.schemas.chat import ChatSessionRead
from app.services.retrieval import RetrievalService, RetrievedChunk

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a precise document assistant.

Answer the user's question using only the supplied context. If the context does
not contain the answer, say that the documents do not contain enough
information. Never invent facts, filenames, or citations.

Cite the sources you use with bracketed numbers that match the context, for
example [1] or [2]. Keep the answer clear, concise, and well formatted in
Markdown when helpful."""


@dataclass(frozen=True)
class ChatTurn:
    chat_session: ChatSession
    knowledge_base: KnowledgeBase
    user_message: ChatMessage
    citations: list[dict]
    prompt_messages: list[BaseMessage]


class ChatService:
    def __init__(
        self,
        *,
        sessions: ChatSessionRepository,
        messages: ChatMessageRepository,
        knowledge_bases: KnowledgeBaseRepository,
        retrieval: RetrievalService,
        settings: Settings,
    ) -> None:
        self._sessions = sessions
        self._messages = messages
        self._knowledge_bases = knowledge_bases
        self._retrieval = retrieval
        self._settings = settings

    # ------------------------------------------------------------------
    # Session and message reads
    # ------------------------------------------------------------------
    def list_sessions(
        self,
        *,
        owner_id: str,
        knowledge_base_id: str,
        limit: int,
        offset: int,
    ) -> tuple[list[ChatSessionRead], int]:
        self._require_knowledge_base(knowledge_base_id, owner_id=owner_id)
        sessions = self._sessions.list(
            owner_id=owner_id,
            knowledge_base_id=knowledge_base_id,
            limit=limit,
            offset=offset,
        )
        total = self._sessions.count(
            owner_id=owner_id,
            knowledge_base_id=knowledge_base_id,
        )
        return [
            ChatSessionRead.model_validate(item) for item in sessions
        ], total

    def create_session(
        self,
        *,
        owner_id: str,
        knowledge_base_id: str,
        title: str | None,
    ) -> ChatSession:
        self._require_knowledge_base(knowledge_base_id, owner_id=owner_id)
        return self._sessions.add(
            owner_id=owner_id,
            knowledge_base_id=knowledge_base_id,
            title=title,
        )

    def get_session(
        self, session_id: str, *, owner_id: str
    ) -> ChatSession:
        chat_session = self._sessions.get(session_id, owner_id=owner_id)
        if chat_session is None:
            raise NotFoundError("Conversation not found.")
        return chat_session

    def list_messages(
        self, session_id: str, *, owner_id: str
    ) -> list[ChatMessage]:
        self.get_session(session_id, owner_id=owner_id)
        return list(
            self._messages.list_for_session(
                session_id, owner_id=owner_id
            )
        )

    def delete_session(self, session_id: str, *, owner_id: str) -> None:
        chat_session = self.get_session(session_id, owner_id=owner_id)
        self._sessions.delete(chat_session)

    # ------------------------------------------------------------------
    # Turn construction
    # ------------------------------------------------------------------
    def begin_turn(
        self,
        *,
        session_id: str,
        owner_id: str,
        message: str,
        top_k: int | None,
    ) -> ChatTurn:
        chat_session = self.get_session(session_id, owner_id=owner_id)
        knowledge_base = self._require_knowledge_base(
            chat_session.knowledge_base_id, owner_id=owner_id
        )

        history = list(
            self._messages.list_for_session(
                session_id,
                owner_id=owner_id,
                limit=self._settings.chat_history_messages,
            )
        )
        chunks = self._retrieval.retrieve(
            collection_name=knowledge_base.vector_collection,
            query=message,
            top_k=top_k,
            owner_id=owner_id,
            knowledge_base_id=knowledge_base.id,
            score_threshold=self._settings.retrieval_score_threshold,
            use_mmr=self._settings.retrieval_use_mmr,
            mmr_lambda=self._settings.retrieval_mmr_lambda,
            fetch_k=self._settings.retrieval_fetch_k,
        )
        citations = [chunk.citation() for chunk in chunks]

        user_message = self._messages.add(
            session_id=chat_session.id,
            role=ChatRole.USER,
            content=message,
        )
        if not chat_session.title:
            title = " ".join(message.split())
            self._sessions.update_title(
                chat_session,
                title[:80] + ("..." if len(title) > 80 else ""),
            )
        self._sessions.touch(chat_session)

        prompt_messages = self._build_prompt(
            history=history,
            chunks=chunks,
            question=message,
        )
        return ChatTurn(
            chat_session=chat_session,
            knowledge_base=knowledge_base,
            user_message=user_message,
            citations=citations,
            prompt_messages=prompt_messages,
        )

    def save_assistant(
        self,
        *,
        session_id: str,
        owner_id: str,
        content: str,
        citations: list[dict] | None,
    ) -> ChatMessage:
        chat_session = self.get_session(session_id, owner_id=owner_id)
        message = self._messages.add(
            session_id=chat_session.id,
            role=ChatRole.ASSISTANT,
            content=content,
            citations=citations,
        )
        self._sessions.touch(chat_session)
        return message

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _require_knowledge_base(
        self, knowledge_base_id: str, *, owner_id: str
    ) -> KnowledgeBase:
        knowledge_base = self._knowledge_bases.get(
            knowledge_base_id, owner_id=owner_id
        )
        if knowledge_base is None:
            raise NotFoundError("Knowledge base not found.")
        return knowledge_base

    @staticmethod
    def _build_prompt(
        *,
        history: list[ChatMessage],
        chunks: list[RetrievedChunk],
        question: str,
    ) -> list[BaseMessage]:
        if chunks:
            context = "\n\n".join(
                (
                    f"[{index}] {chunk.metadata.get('filename', 'Unknown')} "
                    f"(page {chunk.metadata.get('page_number', 1)})\n"
                    f"{chunk.text.strip()}"
                )
                for index, chunk in enumerate(chunks, start=1)
            )
        else:
            context = "No relevant document excerpts were retrieved."

        messages: list[BaseMessage] = [
            SystemMessage(content=SYSTEM_PROMPT)
        ]
        for message in history:
            if message.role == ChatRole.USER:
                messages.append(HumanMessage(content=message.content))
            elif message.role == ChatRole.ASSISTANT:
                messages.append(AIMessage(content=message.content))

        messages.append(
            HumanMessage(
                content=(
                    "Context:\n"
                    f"{context}\n\n"
                    "Question:\n"
                    f"{question}"
                )
            )
        )
        return messages
