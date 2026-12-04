"""Document processing pipeline: extract -> chunk -> embed -> upsert.

This module is deliberately free of FastAPI and SQLAlchemy. It receives an
explicit ``IngestionRequest`` and returns an ``IngestionResult``, so it can run
inside a request, a background task, or a standalone worker process.

Chunk ids are deterministic (``{document_id}:{index}``), which makes retries
idempotent: a re-run overwrites existing vectors and removes chunks that no
longer exist in the new extraction.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document as VectorDocument

from app.services.ingestion.chunking import DocumentChunk, TextChunker
from app.services.ingestion.extraction import ExtractedDocument, TextExtractor
from app.vectorstore.chroma import ChromaVectorStoreFactory

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestionRequest:
    """Everything the pipeline needs, without any database session."""

    document_id: str
    owner_id: str
    knowledge_base_id: str
    collection_name: str
    filename: str
    sha256: str
    extension: str
    source_path: Path
    upload_timestamp: datetime
    embedding_model: str


@dataclass(frozen=True)
class IngestionResult:
    chunk_count: int
    page_count: int
    chunk_ids: tuple[str, ...]


class DocumentPipeline:
    """Pure processing pipeline for one stored document."""

    def __init__(
        self,
        *,
        extractor: TextExtractor,
        chunker: TextChunker,
        vector_store: ChromaVectorStoreFactory,
        batch_size: int = 64,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        self._extractor = extractor
        self._chunker = chunker
        self._vector_store = vector_store
        self._batch_size = batch_size

    def process(self, request: IngestionRequest) -> IngestionResult:
        extracted: ExtractedDocument = self._extractor.extract(
            request.source_path, request.extension
        )
        chunks = self._chunker.chunk(extracted, document_id=request.document_id)

        # Resolve the embedding model identity before writing metadata, so the
        # stored model name/version reflect the model that actually produced
        # the vectors.
        self._vector_store.prepare_embeddings()
        collection = self._vector_store.for_collection(
            request.collection_name, create=True
        )
        chunk_ids = self._upsert(collection, chunks, request)
        self._delete_stale(collection, request.document_id, keep=set(chunk_ids))

        logger.info(
            "Document pipeline finished",
            extra={
                "document_id": request.document_id,
                "knowledge_base_id": request.knowledge_base_id,
                "chunk_count": len(chunk_ids),
                "page_count": extracted.page_count,
            },
        )
        return IngestionResult(
            chunk_count=len(chunk_ids),
            page_count=extracted.page_count,
            chunk_ids=tuple(chunk_ids),
        )

    def _upsert(
        self,
        collection: Chroma,
        chunks: list[DocumentChunk],
        request: IngestionRequest,
    ) -> list[str]:
        model_info = self._vector_store.embedding_model_info
        embedding_model = (
            getattr(model_info, "name", None) or request.embedding_model
        )
        embedding_model_version = getattr(model_info, "version", None)

        chunk_ids: list[str] = []
        for start in range(0, len(chunks), self._batch_size):
            batch = chunks[start : start + self._batch_size]
            documents = [
                self._to_vector_document(
                    chunk,
                    request,
                    embedding_model=embedding_model,
                    embedding_model_version=embedding_model_version,
                )
                for chunk in batch
            ]
            batch_ids = [chunk.chunk_id for chunk in batch]
            # ``add_documents`` uses upsert semantics, so retries are safe.
            collection.add_documents(documents, ids=batch_ids)
            chunk_ids.extend(batch_ids)
        return chunk_ids

    @staticmethod
    def _to_vector_document(
        chunk: DocumentChunk,
        request: IngestionRequest,
        *,
        embedding_model: str,
        embedding_model_version: str | None,
    ) -> VectorDocument:
        # Chroma metadata values must be primitives; TXT has no real page
        # number, so it is stored as page 1 rather than ``None``.
        metadata: dict[str, str | int] = {
            "document_id": request.document_id,
            "user_id": request.owner_id,
            "knowledge_base_id": request.knowledge_base_id,
            "filename": request.filename,
            "page_number": chunk.page_number if chunk.page_number is not None else 1,
            "chunk_id": chunk.chunk_id,
            "chunk_index": chunk.chunk_index,
            "sha256": request.sha256,
            "upload_timestamp": request.upload_timestamp.isoformat(),
            "embedding_model": embedding_model,
            "embedding_model_version": embedding_model_version or "unknown",
        }
        return VectorDocument(
            id=chunk.chunk_id,
            page_content=chunk.text,
            metadata=metadata,
        )

    @staticmethod
    def _delete_stale(
        collection: Chroma, document_id: str, *, keep: set[str]
    ) -> None:
        """Remove chunks left over from an earlier, longer extraction."""
        existing = collection.get(where={"document_id": document_id})
        existing_ids = set(existing.get("ids") or [])
        stale = existing_ids - keep
        if stale:
            collection.delete(ids=sorted(stale))
            logger.info(
                "Removed stale document chunks",
                extra={"document_id": document_id, "removed": len(stale)},
            )
