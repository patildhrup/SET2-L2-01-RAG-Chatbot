"""Chat API contracts, including streaming citation payloads."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_validator

from app.core.enums import ChatRole
from app.schemas.common import APIModel


class Citation(APIModel):
    document_id: str
    filename: str
    page_number: int
    chunk_id: str | None = None
    chunk_index: int | None = None
    score: float | None = None
    snippet: str


class ChatSessionCreate(APIModel):
    title: str | None = Field(default=None, max_length=200)

    @field_validator("title")
    @classmethod
    def _normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ChatSessionRead(APIModel):
    id: str
    owner_id: str
    knowledge_base_id: str
    title: str | None
    created_at: datetime
    updated_at: datetime


class ChatSessionListResponse(APIModel):
    items: list[ChatSessionRead]
    total: int
    limit: int
    offset: int


class ChatMessageRead(APIModel):
    id: str
    conversation_id: str
    role: ChatRole
    content: str
    sources: list[Citation] | None = None
    created_at: datetime


class ChatMessageListResponse(APIModel):
    items: list[ChatMessageRead]


class ChatRequest(APIModel):
    message: str = Field(min_length=1, max_length=8000)
    top_k: int | None = Field(default=None, ge=1, le=20)
    conversation_id: str | None = Field(default=None, description="Conversation ID for flat endpoints")

    @field_validator("message")
    @classmethod
    def _normalize_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be empty.")
        return value
