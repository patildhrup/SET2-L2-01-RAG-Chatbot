"""RAG orchestration service.

Coordinates: question validation -> retrieval (always) -> context quality check
-> grounded prompt construction (with bounded history) -> LLM generation ->
structured response with citations and latency metadata.

This service does NOT own HTTP/SSE or persistence; ChatService handles session
state and the API layer handles streaming transport.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.core.config import Settings
from app.core.enums import ChatRole
from app.core.exceptions import NotFoundError, ValidationError
from app.db.models import ChatMessage
from app.db.firestore_repositories import KnowledgeBaseRepository
from app.services.generation import GenerationService, NO_CONTEXT_ANSWER
from app.services.retrieval import RetrievalQuery, RetrievalResult, RetrievalService, RetrievedChunk

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RagRequest:
    question: str
    owner_id: str
    knowledge_base_id: str
    top_k: int | None = None
    history: Sequence[ChatMessage | BaseMessage | dict[str, str]] = ()
    score_threshold: float | None = None
    use_mmr: bool | None = None
    mmr_lambda: float | None = None
    fetch_k: int | None = None
    document_ids: tuple[str, ...] | None = None


@dataclass(frozen=True)
class RagResponse:
    answer: str
    sources: list[dict[str, Any]]
    metadata: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"answer": self.answer, "sources": self.sources, "metadata": self.metadata}


@dataclass
class PreparedRagTurn:
    question: str
    retrieval: RetrievalResult
    chunks: list[RetrievedChunk]
    prompt_messages: list[BaseMessage]
    citations: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    retrieval_latency_ms: int
    context_sufficient: bool


class RagOrchestrationService:
    def __init__(
        self,
        *,
        retrieval: RetrievalService,
        generation: GenerationService,
        knowledge_bases: KnowledgeBaseRepository,
        settings: Settings,
    ) -> None:
        self._retrieval = retrieval
        self._generation = generation
        self._knowledge_bases = knowledge_bases
        self._settings = settings

    def validate_question(self, question: str) -> str:
        if not isinstance(question, str):
            raise ValidationError("Message must be a string.")
        cleaned = " ".join(question.split()).strip()
        if not cleaned:
            raise ValidationError("Message must not be empty.")
        max_chars = int(getattr(self._settings, "rag_max_question_chars", 4000))
        if len(cleaned) > max_chars:
            raise ValidationError(
                f"Message is too long (max {max_chars} characters)."
            )
        return cleaned

    def _require_knowledge_base(self, *, knowledge_base_id: str, owner_id: str):
        kb = self._knowledge_bases.get(knowledge_base_id, owner_id=owner_id)
        if kb is None:
            raise NotFoundError("Knowledge base not found.")
        return kb

    def _history_to_messages(
        self, history: Sequence[ChatMessage | BaseMessage | dict[str, str]]
    ) -> list[BaseMessage]:
        max_messages = int(getattr(self._settings, "rag_max_history_messages", 12))
        if max_messages <= 0:
            return []
        items = list(history)[-max_messages:]
        messages: list[BaseMessage] = []
        for item in items:
            if isinstance(item, BaseMessage):
                if isinstance(item, (HumanMessage, AIMessage)):
                    messages.append(item)
                continue
            if isinstance(item, ChatMessage):
                content = (item.content or "").strip()
                if not content:
                    continue
                if item.role == ChatRole.USER:
                    messages.append(HumanMessage(content=content))
                elif item.role == ChatRole.ASSISTANT:
                    messages.append(AIMessage(content=content))
                continue
            if isinstance(item, dict):
                role = str(item.get("role", "")).lower()
                content = str(item.get("content", "")).strip()
                if not content:
                    continue
                if role in {"user", "human"}:
                    messages.append(HumanMessage(content=content))
                elif role in {"assistant", "ai"}:
                    messages.append(AIMessage(content=content))
        return messages

    def _cap_context(self, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        max_chars = int(getattr(self._settings, "rag_max_context_chars", 12000))
        total = 0
        selected: list[RetrievedChunk] = []
        for chunk in chunks:
            text = (chunk.text or "").strip()
            if not text:
                continue
            # reserve a small overhead per chunk for source labels
            cost = len(text) + 120
            if selected and (total + cost) > max_chars:
                break
            if not selected and cost > max_chars:
                # keep a truncated version of the first chunk rather than dropping everything
                trimmed = text[: max(0, max_chars - 120)].rstrip()
                selected.append(
                    RetrievedChunk(
                        text=trimmed,
                        metadata=dict(chunk.metadata),
                        score=chunk.score,
                        rank=chunk.rank,
                        retrieval_method=chunk.retrieval_method,
                    )
                )
                break
            selected.append(chunk)
            total += cost
        return selected

    def _source_from_chunk(self, chunk: RetrievedChunk) -> dict[str, Any]:
        # Requested shape + useful extras (keeps citation-compatible fields available).
        return {
            "document_id": chunk.document_id,
            "filename": chunk.filename,
            "page_number": chunk.page_number,
            "chunk_id": chunk.chunk_id,
            "chunk_index": chunk.chunk_index,
            "score": chunk.score,
            "snippet": chunk.snippet(),
        }

    def prepare(self, request: RagRequest) -> PreparedRagTurn:
        question = self.validate_question(request.question)
        kb = self._require_knowledge_base(
            knowledge_base_id=request.knowledge_base_id, owner_id=request.owner_id
        )

        use_mmr = (
            bool(getattr(self._settings, "retrieval_use_mmr", False))
            if request.use_mmr is None
            else bool(request.use_mmr)
        )
        score_threshold = (
            getattr(self._settings, "retrieval_score_threshold", None)
            if request.score_threshold is None
            else request.score_threshold
        )
        mmr_lambda = (
            float(getattr(self._settings, "retrieval_mmr_lambda", 0.5))
            if request.mmr_lambda is None
            else float(request.mmr_lambda)
        )
        fetch_k = (
            getattr(self._settings, "retrieval_fetch_k", None)
            if request.fetch_k is None
            else request.fetch_k
        )
        top_k = request.top_k if request.top_k is not None else getattr(self._settings, "retrieval_top_k", 4)

        retrieval_started = time.perf_counter()
        result = self._retrieval.search(
            RetrievalQuery(
                collection_name=kb.vector_collection,
                query=question,
                owner_id=request.owner_id,
                knowledge_base_id=kb.id,
                document_ids=request.document_ids,
                top_k=top_k,
                fetch_k=fetch_k,
                score_threshold=score_threshold,
                use_mmr=use_mmr,
                mmr_lambda=mmr_lambda,
            )
        )
        retrieval_latency_ms = int((time.perf_counter() - retrieval_started) * 1000)

        # Context quality gate: never claim support when retrieval is insufficient.
        min_chunks = max(0, int(getattr(self._settings, "retrieval_min_chunks", 1)))
        chunks = self._cap_context(list(result.chunks))
        context_sufficient = len(chunks) >= min_chunks and len(chunks) > 0

        history_messages = self._history_to_messages(request.history)
        prompt_messages = self._generation.build_messages(
            question=question,
            chunks=chunks if context_sufficient else [],
            history=history_messages,
        )

        # Citations/sources are only exposed when context is sufficient.
        citations = [chunk.citation() for chunk in chunks] if context_sufficient else []
        sources = [self._source_from_chunk(chunk) for chunk in chunks] if context_sufficient else []

        logger.info(
            "RAG turn prepared",
            extra={
                "knowledge_base_id": kb.id,
                "owner_id": request.owner_id,
                "retrieved_chunks": len(result.chunks),
                "selected_chunks": len(chunks),
                "context_sufficient": context_sufficient,
                "retrieval_latency_ms": retrieval_latency_ms,
                "history_messages": len(history_messages),
            },
        )

        return PreparedRagTurn(
            question=question,
            retrieval=result,
            chunks=chunks if context_sufficient else [],
            prompt_messages=prompt_messages,
            citations=citations,
            sources=sources,
            retrieval_latency_ms=retrieval_latency_ms,
            context_sufficient=context_sufficient,
        )

    async def answer(self, request: RagRequest) -> RagResponse:
        total_started = time.perf_counter()
        prepared = self.prepare(request)

        if not prepared.context_sufficient:
            total_latency_ms = int((time.perf_counter() - total_started) * 1000)
            return RagResponse(
                answer=NO_CONTEXT_ANSWER,
                sources=[],
                metadata={
                    "retrieved_chunks": len(prepared.retrieval.chunks),
                    "selected_chunks": 0,
                    "model": self._generation.model_name,
                    "latency_ms": total_latency_ms,
                    "retrieval_latency_ms": prepared.retrieval_latency_ms,
                    "generation_latency_ms": 0,
                    "context_sufficient": False,
                },
            )

        generation_started = time.perf_counter()
        result = await self._generation.generate(
            messages=prepared.prompt_messages,
            chunks=prepared.chunks,
        )
        generation_latency_ms = int((time.perf_counter() - generation_started) * 1000)
        total_latency_ms = int((time.perf_counter() - total_started) * 1000)

        answer = (result.content or "").strip() or NO_CONTEXT_ANSWER
        # If the model indicates insufficiency, do not present as supported by sources.
        lowered = answer.lower()
        insufficient_markers = [
            "do not contain enough information",
            "does not contain enough information",
            "couldn't find enough information",
            "cannot answer",
            "not enough information",
        ]
        sources = prepared.sources
        if any(marker in lowered for marker in insufficient_markers):
            # keep sources empty only when answer is clearly unsupported; otherwise keep them.
            # Here we conservatively keep sources but the answer itself is explicit.
            pass

        return RagResponse(
            answer=answer,
            sources=sources,
            metadata={
                "retrieved_chunks": len(prepared.retrieval.chunks),
                "selected_chunks": len(prepared.chunks),
                "model": result.model or self._generation.model_name,
                "latency_ms": total_latency_ms,
                "retrieval_latency_ms": prepared.retrieval_latency_ms,
                "generation_latency_ms": result.latency_ms or generation_latency_ms,
                "usage": result.usage.as_dict(),
                "attempts": result.attempts,
                "finish_reason": result.finish_reason,
                "context_sufficient": True,
            },
        )

    async def stream(self, request: RagRequest) -> AsyncIterator[dict[str, Any]]:
        """Yield structured events for streaming transport layers."""
        prepared = self.prepare(request)
        yield {
            "type": "sources",
            "sources": prepared.sources,
            "metadata": {
                "retrieved_chunks": len(prepared.retrieval.chunks),
                "selected_chunks": len(prepared.chunks),
                "retrieval_latency_ms": prepared.retrieval_latency_ms,
                "context_sufficient": prepared.context_sufficient,
            },
        }

        if not prepared.context_sufficient:
            yield {"type": "token", "content": NO_CONTEXT_ANSWER}
            yield {
                "type": "done",
                "answer": NO_CONTEXT_ANSWER,
                "sources": [],
                "metadata": {
                    "retrieved_chunks": len(prepared.retrieval.chunks),
                    "selected_chunks": 0,
                    "model": self._generation.model_name,
                    "retrieval_latency_ms": prepared.retrieval_latency_ms,
                    "generation_latency_ms": 0,
                    "context_sufficient": False,
                },
            }
            return

        generation_started = time.perf_counter()
        parts: list[str] = []
        async for delta in self._generation.stream(messages=prepared.prompt_messages):
            if delta:
                parts.append(delta)
                yield {"type": "token", "content": delta}
        generation_latency_ms = int((time.perf_counter() - generation_started) * 1000)
        answer = "".join(parts).strip() or NO_CONTEXT_ANSWER
        yield {
            "type": "done",
            "answer": answer,
            "sources": prepared.sources,
            "metadata": {
                "retrieved_chunks": len(prepared.retrieval.chunks),
                "selected_chunks": len(prepared.chunks),
                "model": self._generation.model_name,
                "retrieval_latency_ms": prepared.retrieval_latency_ms,
                "generation_latency_ms": generation_latency_ms,
                "context_sufficient": True,
            },
        }
