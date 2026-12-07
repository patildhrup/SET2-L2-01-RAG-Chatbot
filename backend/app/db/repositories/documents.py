"""Tenant-scoped document persistence.

Documents inherit ownership from their knowledge base. Every read used by the
API joins ``knowledge_bases`` and filters on ``owner_id``; the background worker
uses the same scoped lookup.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import DocumentStatus
from app.db.models import Document, KnowledgeBase


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        document_id: str,
        knowledge_base_id: str,
        owner_id: str,
        filename: str,
        content_type: str | None,
        size_bytes: int,
        sha256: str,
        storage_path: str,
    ) -> Document:
        document = Document(
            id=document_id,
            owner_id=owner_id,
            knowledge_base_id=knowledge_base_id,
            filename=filename,
            content_type=content_type,
            file_size=size_bytes,
            file_hash=sha256,
            storage_path=storage_path,
            status=DocumentStatus.UPLOADED,
        )
        self._session.add(document)
        self._session.flush()
        return document

    def find_by_hash(self, *, knowledge_base_id: str, sha256: str) -> Document | None:
        return self._session.scalar(
            select(Document).where(
                Document.knowledge_base_id == knowledge_base_id,
                Document.file_hash == sha256,
            )
        )

    def get_for_owner(
        self, document_id: str, *, knowledge_base_id: str, owner_id: str
    ) -> Document | None:
        return self._session.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.knowledge_base_id == knowledge_base_id,
                Document.owner_id == owner_id,
            )
        )

    def get_for_processing(self, document_id: str, *, owner_id: str) -> Document | None:
        return self._session.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.owner_id == owner_id,
            )
        )

    def list_for_owner(
        self, *, knowledge_base_id: str, owner_id: str, limit: int = 50, offset: int = 0
    ) -> Sequence[Document]:
        statement = (
            select(Document)
            .where(
                Document.knowledge_base_id == knowledge_base_id,
                Document.owner_id == owner_id,
            )
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return self._session.scalars(statement).all()

    def count_for_owner(self, *, knowledge_base_id: str, owner_id: str) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(Document)
                .where(
                    Document.knowledge_base_id == knowledge_base_id,
                    Document.owner_id == owner_id,
                )
            )
            or 0
        )

    def count_by_status(
        self, *, knowledge_base_id: str, owner_id: str
    ) -> dict[DocumentStatus, int]:
        statement = (
            select(Document.status, func.count())
            .where(
                Document.knowledge_base_id == knowledge_base_id,
                Document.owner_id == owner_id,
            )
            .group_by(Document.status)
        )
        return dict(self._session.execute(statement).all())

    def delete(self, document: Document) -> None:
        self._session.delete(document)

    def update_status(
        self, document: Document, status: DocumentStatus, *, error_message: str | None = None, chunk_count: int | None = None
    ) -> None:
        document.status = status
        document.error_message = error_message
        if chunk_count is not None:
            document.total_chunks = chunk_count
        self._session.flush()
