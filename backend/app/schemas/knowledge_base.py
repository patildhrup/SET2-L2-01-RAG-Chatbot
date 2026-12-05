"""Knowledge-base API contracts."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import APIModel


class KnowledgeBaseCreate(APIModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty.")
        return value

    @field_validator("description")
    @classmethod
    def _normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class KnowledgeBaseRead(APIModel):
    id: str
    name: str
    description: str | None
    embedding_model: str
    vector_collection: str
    created_at: datetime
    updated_at: datetime


class KnowledgeBaseListResponse(APIModel):
    items: list[KnowledgeBaseRead]
    total: int
