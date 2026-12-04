"""Background ingestion worker.

``IngestionWorker.process`` is a plain synchronous callable. It creates its own
SQLAlchemy session, marks the document ``processing``, runs the pipeline, and
records ``completed`` or ``failed``. Because it owns its session it can be
called by FastAPI ``BackgroundTasks`` today or by Celery/ARQ/RQ later without
changing the pipeline or the API.

The worker never imports FastAPI; scheduling is the API layer's concern.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.core.enums import DocumentStatus
from app.core.exceptions import AppError
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.services.ingestion.errors import (
    DocumentStorageError,
    IngestionError,
)
from app.services.ingestion.pipeline import (
    DocumentPipeline,
    IngestionRequest,
    IngestionResult,
)
from app.services.ingestion.storage import DocumentStorage

logger = logging.getLogger(__name__)


class IngestionWorker:
    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        pipeline: DocumentPipeline,
        storage: DocumentStorage,
    ) -> None:
        self._session_factory = session_factory
        self._pipeline = pipeline
        self._storage = storage

    def process(self, *, document_id: str, owner_id: str) -> None:
        session = self._session_factory()
        started = time.perf_counter()
        try:
            documents = DocumentRepository(session)
            document = documents.get_for_processing(
                document_id, owner_id=owner_id
            )
            if document is None:
                logger.warning(
                    "Ingestion target not found",
                    extra={"document_id": document_id, "owner_id": owner_id},
                )
                return
            if document.status is DocumentStatus.COMPLETED:
                logger.info(
                    "Document already processed",
                    extra={"document_id": document_id},
                )
                return

            knowledge_base = KnowledgeBaseRepository(session).get(
                document.knowledge_base_id, owner_id=owner_id
            )
            if knowledge_base is None:
                raise IngestionError("The knowledge base no longer exists.")
            if not document.storage_path:
                raise DocumentStorageError("The stored file path is missing.")

            source_path = self._storage.existing_path(document.storage_path)
            extension = Path(document.storage_path).suffix.lower()

            documents.update_status(document, DocumentStatus.PROCESSING)
            session.commit()

            result: IngestionResult = self._pipeline.process(
                IngestionRequest(
                    document_id=document.id,
                    owner_id=owner_id,
                    knowledge_base_id=knowledge_base.id,
                    collection_name=knowledge_base.vector_collection,
                    filename=document.filename,
                    sha256=document.sha256,
                    extension=extension,
                    source_path=source_path,
                    upload_timestamp=document.created_at,
                    embedding_model=knowledge_base.embedding_model,
                )
            )

            documents.update_status(
                document,
                DocumentStatus.COMPLETED,
                error_message=None,
                chunk_count=result.chunk_count,
            )
            session.commit()
            logger.info(
                "Document ingestion completed",
                extra={
                    "document_id": document.id,
                    "knowledge_base_id": knowledge_base.id,
                    "chunk_count": result.chunk_count,
                    "duration_ms": round(
                        (time.perf_counter() - started) * 1000, 2
                    ),
                },
            )
        except AppError as exc:
            session.rollback()
            message = (
                exc.message if exc.expose else "Document processing failed."
            )
            self._mark_failed(
                session,
                document_id=document_id,
                owner_id=owner_id,
                message=message,
            )
            logger.warning(
                "Document ingestion failed",
                extra={
                    "document_id": document_id,
                    "error_code": exc.code,
                    "duration_ms": round(
                        (time.perf_counter() - started) * 1000, 2
                    ),
                },
            )
        except Exception:
            session.rollback()
            self._mark_failed(
                session,
                document_id=document_id,
                owner_id=owner_id,
                message="Document processing failed.",
            )
            logger.exception(
                "Unexpected ingestion failure",
                extra={"document_id": document_id},
            )
        finally:
            session.close()

    def _mark_failed(
        self,
        session: Session,
        *,
        document_id: str,
        owner_id: str,
        message: str,
    ) -> None:
        """Record a failure on a fresh transaction after a rollback."""
        try:
            session.rollback()
            documents = DocumentRepository(session)
            document = documents.get_for_processing(
                document_id, owner_id=owner_id
            )
            if document is None:
                return
            documents.update_status(
                document, DocumentStatus.FAILED, error_message=message
            )
            session.commit()
        except Exception:
            session.rollback()
            logger.exception(
                "Could not record ingestion failure",
                extra={"document_id": document_id},
            )
