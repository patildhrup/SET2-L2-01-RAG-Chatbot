"""Tenant-scoped persistence operations for knowledge bases.

Every read/write takes ``owner_id`` so authorization cannot be forgotten at
the query level. Repositories never commit; the request-scoped session owns
the transaction boundary.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import KnowledgeBase


class KnowledgeBaseRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        owner_id: str,
        name: str,
        description: str | None,
        embedding_model: str,
        vector_collection: str,
        knowledge_base_id: str | None = None,
    ) -> KnowledgeBase:
        values: dict[str, object] = {
            "owner_id": owner_id,
            "name": name.strip(),
            "description": description,
            "embedding_model": embedding_model,
            "vector_collection": vector_collection,
        }
        if knowledge_base_id is not None:
            values["id"] = knowledge_base_id
        knowledge_base = KnowledgeBase(**values)
        self._session.add(knowledge_base)
        self._session.flush()
        return knowledge_base

    def get(self, knowledge_base_id: str, *, owner_id: str) -> KnowledgeBase | None:
        return self._session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.owner_id == owner_id,
            )
        )

    def list(
        self, *, owner_id: str, limit: int = 50, offset: int = 0
    ) -> Sequence[KnowledgeBase]:
        statement = (
            select(KnowledgeBase)
            .where(KnowledgeBase.owner_id == owner_id)
            .order_by(KnowledgeBase.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return self._session.scalars(statement).all()

    def count(self, *, owner_id: str) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(KnowledgeBase)
                .where(KnowledgeBase.owner_id == owner_id)
            )
            or 0
        )

    def delete(self, knowledge_base_id: str, *, owner_id: str) -> bool:
        """Delete only if the knowledge base belongs to ``owner_id``."""
        knowledge_base = self.get(knowledge_base_id, owner_id=owner_id)
        if knowledge_base is None:
            return False
        self._session.delete(knowledge_base)
        return True
