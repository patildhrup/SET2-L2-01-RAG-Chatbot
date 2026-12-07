"""Knowledge-base orchestration."""

from __future__ import annotations

from collections.abc import Sequence

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import KnowledgeBase
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.utils.ids import new_id
from app.vectorstore.chroma import ChromaVectorStoreFactory, vector_collection_name


class KnowledgeBaseService:
    def __init__(
        self,
        *,
        knowledge_bases: KnowledgeBaseRepository,
        vector_store: ChromaVectorStoreFactory,
        settings: Settings,
    ) -> None:
        self._knowledge_bases = knowledge_bases
        self._vector_store = vector_store
        self._settings = settings

    def list(self, *, owner_id: str) -> Sequence[KnowledgeBase]:
        return self._knowledge_bases.list(owner_id=owner_id, limit=100)

    def get(self, knowledge_base_id: str, *, owner_id: str) -> KnowledgeBase:
        knowledge_base = self._knowledge_bases.get(knowledge_base_id, owner_id=owner_id)
        if knowledge_base is None:
            raise NotFoundError("Knowledge base not found.")
        return knowledge_base

    def create(
        self,
        *,
        owner_id: str,
        name: str,
        description: str | None,
    ) -> KnowledgeBase:
        knowledge_base_id = new_id()
        try:
            return self._knowledge_bases.add(
                knowledge_base_id=knowledge_base_id,
                owner_id=owner_id,
                name=name,
                description=description,
                embedding_model=self._settings.embedding_model,
                vector_collection=vector_collection_name(knowledge_base_id),
            )
        except Exception as exc:
            # Check for unique constraint violation (SQLite/PostgreSQL formats)
            err_str = str(exc).lower()
            if "unique constraint" in err_str and ("owner_id" in err_str or "name" in err_str or "uq_knowledge_bases_owner_name" in err_str):
                raise ConflictError("A knowledge base with this name already exists.") from exc
            raise

    def delete(self, knowledge_base_id: str, *, owner_id: str) -> None:
        knowledge_base = self.get(knowledge_base_id, owner_id=owner_id)
        try:
            self._vector_store.delete_collection(knowledge_base.vector_collection)
        except Exception:
            # Best effort: do not orphan metadata if vectors missing
            pass
        deleted = self._knowledge_bases.delete(knowledge_base_id, owner_id=owner_id)
        if not deleted:
            raise NotFoundError("Knowledge base not found.")
