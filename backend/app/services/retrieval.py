"""Vector retrieval for chat turns.

This module owns retrieval only: query embedding, vector search, filtering,
ranking, deduplication, and optional extension points. It does not know about
FastAPI routes or prompt construction.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Protocol, Sequence

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from app.vectorstore.chroma import ChromaVectorStoreFactory

logger = logging.getLogger(__name__)


class QueryRewriter(Protocol):
    """Optional hook: rewrite/expand a query before embedding."""

    def rewrite(self, query: str) -> str: ...


class Reranker(Protocol):
    """Optional hook: rerank retrieved candidates (e.g. cross-encoder)."""

    def rerank(
        self, query: str, chunks: list["RetrievedChunk"]
    ) -> list["RetrievedChunk"]: ...


class HybridSearcher(Protocol):
    """Optional hook: lexical/hybrid search merged with vector results."""

    def search(
        self,
        *,
        query: str,
        collection_name: str,
        owner_id: str | None,
        knowledge_base_id: str | None,
        document_ids: Sequence[str] | None,
        top_k: int,
    ) -> list["RetrievedChunk"]: ...


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


@dataclass(frozen=True)
class RetrievalQuery:
    """All inputs needed for a single retrieval operation."""

    collection_name: str
    query: str
    owner_id: str | None = None
    knowledge_base_id: str | None = None
    document_ids: tuple[str, ...] | None = None
    top_k: int = 4
    fetch_k: int | None = None
    score_threshold: float | None = None
    use_mmr: bool = False
    mmr_lambda: float = 0.5


@dataclass(frozen=True)
class RetrievedChunk:
    """A ranked retrieval hit with preserved source metadata."""

    text: str
    metadata: dict[str, Any]
    score: float | None
    rank: int = 0
    retrieval_method: str = "similarity"

    @property
    def document_id(self) -> str:
        return str(self.metadata.get("document_id", ""))

    @property
    def filename(self) -> str:
        return str(self.metadata.get("filename", "Unknown document"))

    @property
    def page_number(self) -> int:
        return max(1, _coerce_int(self.metadata.get("page_number", 1), 1))

    @property
    def chunk_id(self) -> str | None:
        value = self.metadata.get("chunk_id")
        if value is None or value == "":
            return None
        return str(value)

    @property
    def chunk_index(self) -> int | None:
        value = self.metadata.get("chunk_index")
        if value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @property
    def knowledge_base_id(self) -> str | None:
        value = self.metadata.get("knowledge_base_id")
        return str(value) if value else None

    @property
    def owner_id(self) -> str | None:
        value = self.metadata.get("user_id") or self.metadata.get("owner_id")
        return str(value) if value else None

    def snippet(self, limit: int = 320) -> str:
        text = " ".join(self.text.split())
        if len(text) > limit:
            return text[: max(0, limit - 3)].rstrip() + "..."
        return text

    def as_source(self) -> dict[str, Any]:
        """Stable, API-friendly representation of a retrieved chunk."""
        return {
            "text": self.text,
            "document_id": self.document_id,
            "filename": self.filename,
            "page_number": self.page_number,
            "chunk_id": self.chunk_id,
            "chunk_index": self.chunk_index,
            "knowledge_base_id": self.knowledge_base_id,
            "score": self.score,
            "rank": self.rank,
            "retrieval_method": self.retrieval_method,
            "metadata": dict(self.metadata),
        }

    def citation(self) -> dict[str, Any]:
        """Compact citation payload used by chat streaming/history."""
        return {
            "document_id": self.document_id,
            "filename": self.filename,
            "page_number": self.page_number,
            "chunk_id": self.chunk_id,
            "chunk_index": self.chunk_index,
            "score": self.score,
            "snippet": self.snippet(),
        }


@dataclass(frozen=True)
class RetrievalResult:
    """Ranked retrieval output plus lightweight diagnostics."""

    query: str
    chunks: list[RetrievedChunk] = field(default_factory=list)
    total_candidates: int = 0
    filtered_out: int = 0
    duplicates_removed: int = 0
    method: str = "similarity"

    def as_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "method": self.method,
            "total_candidates": self.total_candidates,
            "filtered_out": self.filtered_out,
            "duplicates_removed": self.duplicates_removed,
            "results": [chunk.as_source() for chunk in self.chunks],
        }


class RetrievalService:
    """Modular semantic retrieval over a per-knowledge-base Chroma collection."""

    def __init__(
        self,
        *,
        vector_store: ChromaVectorStoreFactory,
        embeddings: Embeddings | None = None,
        default_top_k: int = 4,
        default_score_threshold: float | None = None,
        default_fetch_k: int = 20,
        default_mmr_lambda: float = 0.5,
        query_rewriter: QueryRewriter | None = None,
        reranker: Reranker | None = None,
        hybrid_searcher: HybridSearcher | None = None,
    ) -> None:
        if default_top_k <= 0:
            raise ValueError("default_top_k must be positive")
        if default_fetch_k <= 0:
            raise ValueError("default_fetch_k must be positive")
        if not 0.0 <= default_mmr_lambda <= 1.0:
            raise ValueError("default_mmr_lambda must be between 0 and 1")
        self._vector_store = vector_store
        self._embeddings = embeddings or getattr(vector_store, "embeddings", None)
        self._default_top_k = default_top_k
        self._default_score_threshold = default_score_threshold
        self._default_fetch_k = default_fetch_k
        self._default_mmr_lambda = default_mmr_lambda
        self._query_rewriter = query_rewriter
        self._reranker = reranker
        self._hybrid_searcher = hybrid_searcher

    @property
    def embeddings(self) -> Embeddings | None:
        return self._embeddings

    def retrieve(
        self,
        *,
        collection_name: str,
        query: str,
        top_k: int | None = None,
        owner_id: str | None = None,
        knowledge_base_id: str | None = None,
        document_ids: Sequence[str] | None = None,
        score_threshold: float | None = None,
        use_mmr: bool = False,
        mmr_lambda: float | None = None,
        fetch_k: int | None = None,
        where: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        """Backward-compatible convenience wrapper returning ranked chunks."""
        request = RetrievalQuery(
            collection_name=collection_name,
            query=query,
            owner_id=owner_id,
            knowledge_base_id=knowledge_base_id,
            document_ids=tuple(document_ids) if document_ids else None,
            top_k=self._resolve_top_k(top_k),
            fetch_k=fetch_k,
            score_threshold=(
                self._default_score_threshold
                if score_threshold is None
                else score_threshold
            ),
            use_mmr=use_mmr,
            mmr_lambda=self._default_mmr_lambda if mmr_lambda is None else mmr_lambda,
        )
        return self.search(request, where=where).chunks

    def search(
        self,
        request: RetrievalQuery,
        *,
        where: dict[str, Any] | None = None,
    ) -> RetrievalResult:
        """Run retrieval and return ranked chunks with diagnostics."""
        query = (request.query or "").strip()
        if not query:
            raise ValueError("query must not be empty")

        top_k = self._resolve_top_k(request.top_k)
        fetch_k = self._resolve_fetch_k(request.fetch_k, top_k, request.use_mmr)
        score_threshold = (
            self._default_score_threshold
            if request.score_threshold is None
            else request.score_threshold
        )
        mmr_lambda = request.mmr_lambda
        if not 0.0 <= mmr_lambda <= 1.0:
            raise ValueError("mmr_lambda must be between 0 and 1")

        search_query = self._rewrite_query(query)
        metadata_filter = self._build_metadata_filter(
            owner_id=request.owner_id,
            knowledge_base_id=request.knowledge_base_id,
            document_ids=request.document_ids,
            extra=where,
        )

        logger.info(
            "Retrieval started",
            extra={
                "collection": request.collection_name,
                "top_k": top_k,
                "fetch_k": fetch_k,
                "use_mmr": request.use_mmr,
                "score_threshold": score_threshold,
                "has_document_filter": bool(request.document_ids),
                "has_owner_filter": bool(request.owner_id),
            },
        )

        try:
            collection = self._vector_store.for_collection(
                request.collection_name, create=False
            )
        except Exception:
            logger.info(
                "No retrievable vectors for collection",
                extra={"collection": request.collection_name},
                exc_info=True,
            )
            return RetrievalResult(
                query=query,
                chunks=[],
                method="mmr" if request.use_mmr else "similarity",
            )

        candidates = self._run_vector_search(
            collection=collection,
            query=search_query,
            top_k=top_k,
            fetch_k=fetch_k,
            use_mmr=request.use_mmr,
            mmr_lambda=mmr_lambda,
            metadata_filter=metadata_filter,
        )

        if self._hybrid_searcher is not None:
            try:
                hybrid = self._hybrid_searcher.search(
                    query=search_query,
                    collection_name=request.collection_name,
                    owner_id=request.owner_id,
                    knowledge_base_id=request.knowledge_base_id,
                    document_ids=request.document_ids,
                    top_k=fetch_k,
                )
                candidates.extend(hybrid)
            except Exception:
                logger.exception(
                    "Hybrid search hook failed; using vector results only",
                    extra={"collection": request.collection_name},
                )

        total_candidates = len(candidates)
        filtered, filtered_out = self._apply_filters(
            candidates,
            owner_id=request.owner_id,
            knowledge_base_id=request.knowledge_base_id,
            document_ids=request.document_ids,
            score_threshold=score_threshold,
        )
        deduped, duplicates_removed = self._dedupe(filtered)

        if self._reranker is not None and deduped:
            try:
                deduped = self._reranker.rerank(search_query, deduped)
            except Exception:
                logger.exception(
                    "Reranker hook failed; keeping vector ranking",
                    extra={"collection": request.collection_name},
                )

        ranked = deduped[:top_k]
        ranked = [
            RetrievedChunk(
                text=chunk.text,
                metadata=dict(chunk.metadata),
                score=chunk.score,
                rank=index,
                retrieval_method=chunk.retrieval_method,
            )
            for index, chunk in enumerate(ranked, start=1)
        ]

        logger.info(
            "Retrieval completed",
            extra={
                "collection": request.collection_name,
                "query_length": len(query),
                "result_count": len(ranked),
                "total_candidates": total_candidates,
                "filtered_out": filtered_out,
                "duplicates_removed": duplicates_removed,
                "method": "mmr" if request.use_mmr else "similarity",
            },
        )
        return RetrievalResult(
            query=query,
            chunks=ranked,
            total_candidates=total_candidates,
            filtered_out=filtered_out,
            duplicates_removed=duplicates_removed,
            method="mmr" if request.use_mmr else "similarity",
        )

    def _run_vector_search(
        self,
        *,
        collection: Any,
        query: str,
        top_k: int,
        fetch_k: int,
        use_mmr: bool,
        mmr_lambda: float,
        metadata_filter: dict[str, Any] | None,
    ) -> list[RetrievedChunk]:
        method = "mmr" if use_mmr else "similarity"
        try:
            if use_mmr:
                return self._search_mmr(
                    collection=collection,
                    query=query,
                    top_k=top_k,
                    fetch_k=fetch_k,
                    mmr_lambda=mmr_lambda,
                    metadata_filter=metadata_filter,
                )
            return self._search_similarity(
                collection=collection,
                query=query,
                top_k=top_k,
                metadata_filter=metadata_filter,
            )
        except Exception:
            logger.warning(
                "Primary vector search failed",
                extra={"method": method, "has_filter": bool(metadata_filter)},
                exc_info=True,
            )
            # Fallback for collections/backends that do not support filter/score APIs.
            try:
                docs = collection.similarity_search(query, k=top_k)
            except Exception:
                logger.info("Vector search unavailable", exc_info=True)
                return []
            return [
                self._chunk_from_document(document, score=None, method=method)
                for document in docs
            ]

    def _search_similarity(
        self,
        *,
        collection: Any,
        query: str,
        top_k: int,
        metadata_filter: dict[str, Any] | None,
    ) -> list[RetrievedChunk]:
        # Prefer explicit query embedding via the centralized embedding service.
        query_vector = self._embed_query(query)
        if query_vector is not None and hasattr(
            collection, "similarity_search_by_vector_with_relevance_scores"
        ):
            try:
                matches = collection.similarity_search_by_vector_with_relevance_scores(
                    query_vector, k=top_k, filter=metadata_filter
                )
                return [
                    self._chunk_from_document(doc, score=score, method="similarity")
                    for doc, score in matches
                ]
            except TypeError:
                # Older LangChain signatures may not accept filter.
                if metadata_filter is None:
                    matches = collection.similarity_search_by_vector_with_relevance_scores(
                        query_vector, k=top_k
                    )
                    return [
                        self._chunk_from_document(
                            doc, score=score, method="similarity"
                        )
                        for doc, score in matches
                    ]

        if hasattr(collection, "similarity_search_with_relevance_scores"):
            try:
                matches = collection.similarity_search_with_relevance_scores(
                    query, k=top_k, filter=metadata_filter
                )
            except TypeError:
                matches = collection.similarity_search_with_relevance_scores(
                    query, k=top_k
                )
            return [
                self._chunk_from_document(doc, score=score, method="similarity")
                for doc, score in matches
            ]

        # Last-resort API.
        matches = collection.similarity_search_with_score(
            query, k=top_k, filter=metadata_filter
        )
        return [
            self._chunk_from_document(doc, score=score, method="similarity")
            for doc, score in matches
        ]

    def _search_mmr(
        self,
        *,
        collection: Any,
        query: str,
        top_k: int,
        fetch_k: int,
        mmr_lambda: float,
        metadata_filter: dict[str, Any] | None,
    ) -> list[RetrievedChunk]:
        query_vector = self._embed_query(query)

        if query_vector is not None and hasattr(
            collection, "max_marginal_relevance_search_by_vector"
        ):
            try:
                docs = collection.max_marginal_relevance_search_by_vector(
                    query_vector,
                    k=top_k,
                    fetch_k=fetch_k,
                    lambda_mult=mmr_lambda,
                    filter=metadata_filter,
                )
            except TypeError:
                docs = collection.max_marginal_relevance_search_by_vector(
                    query_vector,
                    k=top_k,
                    fetch_k=fetch_k,
                    lambda_mult=mmr_lambda,
                )
            return [
                self._chunk_from_document(doc, score=None, method="mmr")
                for doc in docs
            ]

        try:
            docs = collection.max_marginal_relevance_search(
                query,
                k=top_k,
                fetch_k=fetch_k,
                lambda_mult=mmr_lambda,
                filter=metadata_filter,
            )
        except TypeError:
            docs = collection.max_marginal_relevance_search(
                query,
                k=top_k,
                fetch_k=fetch_k,
                lambda_mult=mmr_lambda,
            )
        return [
            self._chunk_from_document(doc, score=None, method="mmr")
            for doc in docs
        ]

    def _embed_query(self, query: str) -> list[float] | None:
        """Use the centralized embedding service when available."""
        if self._embeddings is None:
            return None
        embed_query = getattr(self._embeddings, "embed_query", None)
        if not callable(embed_query):
            return None
        try:
            vector = embed_query(query)
        except Exception:
            logger.exception("Query embedding failed; falling back to store query embedding")
            return None
        if not isinstance(vector, list):
            try:
                vector = list(vector)
            except TypeError:
                return None
        return [float(value) for value in vector]

    def _rewrite_query(self, query: str) -> str:
        if self._query_rewriter is None:
            return query
        try:
            rewritten = self._query_rewriter.rewrite(query)
        except Exception:
            logger.exception("Query rewrite hook failed; using original query")
            return query
        rewritten = (rewritten or "").strip()
        return rewritten or query

    @staticmethod
    def _chunk_from_document(
        document: Document, *, score: Any, method: str
    ) -> RetrievedChunk:
        metadata = dict(document.metadata or {})
        return RetrievedChunk(
            text=document.page_content or "",
            metadata=metadata,
            score=_coerce_float(score),
            retrieval_method=method,
        )

    def _apply_filters(
        self,
        chunks: list[RetrievedChunk],
        *,
        owner_id: str | None,
        knowledge_base_id: str | None,
        document_ids: Sequence[str] | None,
        score_threshold: float | None,
    ) -> tuple[list[RetrievedChunk], int]:
        allowed_docs = {str(item) for item in document_ids} if document_ids else None
        kept: list[RetrievedChunk] = []
        filtered_out = 0

        for chunk in chunks:
            metadata = chunk.metadata
            chunk_owner = metadata.get("user_id") or metadata.get("owner_id")
            chunk_kb = metadata.get("knowledge_base_id")
            chunk_doc = str(metadata.get("document_id", ""))

            if owner_id and str(chunk_owner) != str(owner_id):
                filtered_out += 1
                continue
            if knowledge_base_id and str(chunk_kb) != str(knowledge_base_id):
                filtered_out += 1
                continue
            if allowed_docs is not None and chunk_doc not in allowed_docs:
                filtered_out += 1
                continue
            if score_threshold is not None and chunk.score is not None:
                # Chroma/LangChain relevance scores are normalized so higher is better.
                # For raw distances (where lower is better) callers should not set a
                # relevance threshold; we only apply when score looks like relevance.
                if 0.0 <= chunk.score <= 1.0 and chunk.score < score_threshold:
                    filtered_out += 1
                    continue
            if not chunk.text.strip():
                filtered_out += 1
                continue
            kept.append(chunk)

        return kept, filtered_out

    @staticmethod
    def _dedupe(chunks: list[RetrievedChunk]) -> tuple[list[RetrievedChunk], int]:
        seen: set[str] = set()
        deduped: list[RetrievedChunk] = []
        removed = 0

        for chunk in chunks:
            key = str(chunk.metadata.get("chunk_id") or "").strip()
            if not key:
                key = (
                    f"{chunk.metadata.get('document_id', '')}:"
                    f"{chunk.metadata.get('chunk_index', '')}:"
                    f"{' '.join(chunk.text.split())[:200]}"
                )
            if key in seen:
                removed += 1
                continue
            seen.add(key)
            deduped.append(chunk)

        return deduped, removed

    @staticmethod
    def _build_metadata_filter(
        *,
        owner_id: str | None,
        knowledge_base_id: str | None,
        document_ids: Sequence[str] | None,
        extra: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        conditions: list[dict[str, Any]] = []
        if owner_id:
            conditions.append({"user_id": str(owner_id)})
        if knowledge_base_id:
            conditions.append({"knowledge_base_id": str(knowledge_base_id)})
        if document_ids:
            ids = [str(item) for item in document_ids if str(item).strip()]
            if len(ids) == 1:
                conditions.append({"document_id": ids[0]})
            elif ids:
                conditions.append({"document_id": {"$in": ids}})
        if extra:
            conditions.append(extra)

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def _resolve_top_k(self, top_k: int | None) -> int:
        value = self._default_top_k if top_k is None else top_k
        if value <= 0:
            raise ValueError("top_k must be positive")
        return value

    def _resolve_fetch_k(self, fetch_k: int | None, top_k: int, use_mmr: bool) -> int:
        value = fetch_k or max(self._default_fetch_k, top_k)
        if value <= 0:
            raise ValueError("fetch_k must be positive")
        if use_mmr and value < top_k:
            raise ValueError("fetch_k must be >= top_k when using MMR")
        return value
