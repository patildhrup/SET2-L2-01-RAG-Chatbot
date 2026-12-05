"""Tenant-scoped persistence for conversations and messages."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import ChatRole
from app.db.models import ChatMessage, ChatSession, utcnow


class ChatSessionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        owner_id: str,
        knowledge_base_id: str,
        title: str | None,
    ) -> ChatSession:
        chat_session = ChatSession(
            owner_id=owner_id,
            knowledge_base_id=knowledge_base_id,
            title=title,
        )
        self._session.add(chat_session)
        self._session.flush()
        return chat_session

    def get(self, session_id: str, *, owner_id: str) -> ChatSession | None:
        return self._session.scalar(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.owner_id == owner_id,
            )
        )

    def list(
        self,
        *,
        owner_id: str,
        knowledge_base_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[ChatSession]:
        statement = select(ChatSession).where(
            ChatSession.owner_id == owner_id
        )
        if knowledge_base_id is not None:
            statement = statement.where(
                ChatSession.knowledge_base_id == knowledge_base_id
            )
        statement = (
            statement.order_by(ChatSession.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return self._session.scalars(statement).all()

    def count(
        self,
        *,
        owner_id: str,
        knowledge_base_id: str | None = None,
    ) -> int:
        statement = (
            select(func.count())
            .select_from(ChatSession)
            .where(ChatSession.owner_id == owner_id)
        )
        if knowledge_base_id is not None:
            statement = statement.where(
                ChatSession.knowledge_base_id == knowledge_base_id
            )
        return self._session.scalar(statement) or 0

    def update_title(self, chat_session: ChatSession, title: str) -> None:
        chat_session.title = title
        self._session.flush()

    def touch(self, chat_session: ChatSession) -> None:
        chat_session.updated_at = utcnow()
        self._session.flush()

    def delete(self, chat_session: ChatSession) -> None:
        self._session.delete(chat_session)
        self._session.flush()


class ChatMessageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        session_id: str,
        role: ChatRole,
        content: str,
        citations: list[dict] | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            session_id=session_id,
            role=role,
            content=content,
            citations=citations,
        )
        self._session.add(message)
        self._session.flush()
        return message

    def list_for_session(
        self,
        session_id: str,
        *,
        owner_id: str,
        limit: int = 200,
    ) -> Sequence[ChatMessage]:
        statement = (
            select(ChatMessage)
            .join(ChatSession, ChatSession.id == ChatMessage.session_id)
            .where(
                ChatMessage.session_id == session_id,
                ChatSession.owner_id == owner_id,
            )
            .order_by(ChatMessage.created_at.asc())
            .limit(limit)
        )
        return self._session.scalars(statement).all()
