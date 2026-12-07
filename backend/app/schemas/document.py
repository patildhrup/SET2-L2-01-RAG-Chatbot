"""Document API contracts."""

from __future__ import annotations

from datetime import datetime

from app.core.enums import DocumentStatus
from app.schemas.common import APIModel


class DocumentRead(APIModel):
    id: str
    knowledge_base_id: str
    owner_id: str
    filename: str
    content_type: str | None
    file_size: int
    file_hash: str
    storage_path: str | None
    status: DocumentStatus
    error_message: str | None
    total_chunks: int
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
