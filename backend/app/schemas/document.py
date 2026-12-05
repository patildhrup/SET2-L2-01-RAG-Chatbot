"""Document API contracts."""

from __future__ import annotations

from datetime import datetime

from app.core.enums import DocumentStatus
from app.schemas.common import APIModel


class DocumentRead(APIModel):
    id: str
    knowledge_base_id: str
    filename: str
    content_type: str | None
    size_bytes: int
    sha256: str
    status: DocumentStatus
    error_message: str | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(APIModel):
    items: list[DocumentRead]
    total: int
    limit: int
    offset: int


class DocumentStats(APIModel):
    total: int
    uploaded: int
    processing: int
    completed: int
    failed: int
