"""Relational metadata model for Supabase PostgreSQL.

Vectors live in ChromaDB; this schema stores ownership, lifecycle state,
and conversation history. All primary keys are UUIDs with proper
foreign key relationships for data integrity.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ChatRole, DocumentStatus
from app.db.base import Base
from app.utils.ids import new_id


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


DOCUMENT_STATUS = SAEnum(
    DocumentStatus,
    native_enum=False,
    values_callable=lambda enum: [member.value for member in enum],
    length=20,
    validate_strings=True,
    create_constraint=True,
)

CHAT_ROLE = SAEnum(
    ChatRole,
    native_enum=False,
    values_callable=lambda enum: [member.value for member in enum],
    length=20,
    validate_strings=True,
    create_constraint=True,
)


class User(Base, TimestampMixin):
    """User account (synced from Supabase Auth or local)."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        String(36), primary_key=True, default=new_id
    )
    email: Mapped[str] = mapped_column(
        String(320), unique=True, index=True, nullable=False
    )
    full_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Relationships
    knowledge_bases: Mapped[list["KnowledgeBase"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class KnowledgeBase(Base, TimestampMixin):
    """A user-owned, physically isolated vector collection."""

    __tablename__ = "knowledge_bases"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", name="uq_knowledge_bases_owner_name"),
    )

    id: Mapped[UUID] = mapped_column(
        String(36), primary_key=True, default=new_id
    )
    owner_id: Mapped[UUID] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding_model: Mapped[str] = mapped_column(String(255), nullable=False)
    vector_collection: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True
    )

    # Relationships
    owner: Mapped["User"] = relationship(back_populates="knowledge_bases")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="knowledge_base",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(
        back_populates="knowledge_base",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Document(Base, TimestampMixin):
    """An uploaded source file and its ingestion state."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint(
            "knowledge_base_id", "file_hash", name="uq_documents_kb_file_hash"
        ),
        Index("ix_documents_kb_status", "knowledge_base_id", "status"),
        Index("ix_documents_owner", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(
        String(36), primary_key=True, default=new_id
    )
    owner_id: Mapped[UUID] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    knowledge_base_id: Mapped[UUID] = mapped_column(
        String(36),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(127), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)

    @property
    def size_bytes(self) -> int:
        return self.file_size

    @property
    def chunk_count(self) -> int:
        return self.total_chunks

    @property
    def sha256(self) -> str:
        return self.file_hash
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[DocumentStatus] = mapped_column(
        DOCUMENT_STATUS, default=DocumentStatus.UPLOADED, nullable=False
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_chunks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    owner: Mapped["User"] = relationship(back_populates="documents")
    knowledge_base: Mapped["KnowledgeBase"] = relationship(back_populates="documents")


class ChatSession(Base, TimestampMixin):
    """A conversation scoped to one knowledge base."""

    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(
        String(36), primary_key=True, default=new_id
    )
    owner_id: Mapped[UUID] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    knowledge_base_id: Mapped[UUID] = mapped_column(
        String(36),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Relationships
    owner: Mapped["User"] = relationship(back_populates="chat_sessions")
    knowledge_base: Mapped["KnowledgeBase"] = relationship(back_populates="chat_sessions")
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    """One turn in a conversation, optionally carrying retrieved citations."""

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        String(36), primary_key=True, default=new_id
    )
    conversation_id: Mapped[UUID] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[ChatRole] = mapped_column(CHAT_ROLE, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    # Relationships
    session: Mapped["ChatSession"] = relationship(back_populates="messages")


class RefreshToken(Base, TimestampMixin):
    """Refresh token for JWT rotation."""

    __tablename__ = "refresh_tokens"

    id: Mapped[UUID] = mapped_column(
        String(36), primary_key=True, default=new_id
    )
    user_id: Mapped[UUID] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    user: Mapped["User"] = relationship(back_populates="refresh_tokens")
