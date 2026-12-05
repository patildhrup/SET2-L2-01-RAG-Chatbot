"""Vector retrieval for chat turns."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.vectorstore.chroma import ChromaVectorStoreFactory

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    metadata: dict[str, Any]
    score: float | None

    def citation(self) -> dict[str, Any]:
        metadata = self.metadata
        snippet = " ".join(self.text.split())
        if len(snippet) > 320:
            snippet = snippet[:317].rstrip() + "..."
        page_number = metadata.get("page_number", 1)
        try:
            page_number = int(page_number)
        except (TypeError, ValueError):
            page_number = 1
        chunk_index = metadata.get("chunk_index")
        try:
            chunk_index = int(chunk_index) if chunk_index is not None else None
        except (TypeError, ValueError):
            chunk_index = None
        return {
            "document_id": str(metadata.get("document_id", "")),
            "filename": str(metadata.get("filename", "Unknown document")),
            "page_number": page_number,
            "chunk_id": metadata.get("chunk_id"),
            "chunk_index": chunk_index,
            "score": self.score,
            "snippet": snippet,
        }


class RetrievalService:
    def __init__(
        self,
        *,
        vector_store: ChromaVectorStoreFactory,
        default_top_k: int,
    ) -> None:
        self._vector_store = vector_store
        self._default_top_k = default_top_k

    def retrieve(
        self,
        *,
        collection_name: str,
        query: str,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        k = top_k or self._default_top_k
        try:
            collection = self._vector_store.for_collection(
                collection_name, create=False
            )
            matches = collection.similarity_search_with_score(query, k=k)
        except Exception:
            logger.info(
                "No retrievable vectors for collection",
                extra={"collection": collection_name},
                exc_info=True,
            )
            return []

        return [
            RetrievedChunk(
                text=document.page_content,
                metadata=dict(document.metadata or {}),
                score=float(score) if score is not None else None,
            )
            for document, score in matches
        ]
