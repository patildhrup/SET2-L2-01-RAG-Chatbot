"""Upload orchestration: validate, store, deduplicate, and register a document.

The service never commits. The request-scoped session owns the transaction so
the API can commit explicitly before handing the document to a background
worker. It also never imports FastAPI: it accepts a plain binary stream.
"""

from __future__ import annotations

import logging
from typing import BinaryIO

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import NotFoundError
from app.db.models import Document
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.services.ingestion.errors import DuplicateDocumentError
from app.services.ingestion.storage import DocumentStorage, StoredFile
from app.services.ingestion.validation import UploadValidator, ValidatedUpload
from app.utils.ids import new_id

logger = logging.getLogger(__name__)


class IngestionService:
    """Registers uploads; heavy processing is delegated to ``IngestionWorker``."""

    def __init__(
        self,
        *,
        knowledge_bases: KnowledgeBaseRepository,
        documents: DocumentRepository,
        validator: UploadValidator,
        storage: DocumentStorage,
        max_upload_bytes: int,
    ) -> None:
        self._knowledge_bases = knowledge_bases
        self._documents = documents
        self._validator = validator
        self._storage = storage
        self._max_upload_bytes = max_upload_bytes

    def register_upload(
        self,
        *,
        knowledge_base_id: str,
        owner_id: str,
        owner_key: str,
        source: BinaryIO,
        filename: str | None,
        content_type: str | None,
        declared_size: int | None,
    ) -> Document:
        knowledge_base = self._knowledge_bases.get(
            knowledge_base_id, owner_id=owner_id
        )
        if knowledge_base is None:
            raise NotFoundError("Knowledge base not found.")

        validated: ValidatedUpload = self._validator.validate_metadata(
            filename=filename,
            content_type=content_type,
            declared_size=declared_size,
        )

        document_id = new_id()
        stored: StoredFile = self._storage.save(
            source,
            owner_key=owner_key,
            knowledge_base_id=knowledge_base.id,
            document_id=document_id,
            extension=validated.extension,
            max_bytes=self._max_upload_bytes,
        )

        try:
            self._validator.validate_content(stored.path, validated.extension)
        except Exception:
            self._storage.delete(stored.path)
            raise

        existing = self._documents.find_by_hash(
            knowledge_base_id=knowledge_base.id, sha256=stored.sha256
        )
        if existing is not None:
            self._storage.delete(stored.path)
            raise DuplicateDocumentError(
                "This document has already been uploaded.",
                details={
                    "document_id": existing.id,
                    "status": existing.status.value,
                },
            )

        try:
            document = self._documents.add(
                document_id=document_id,
                knowledge_base_id=knowledge_base.id,
                filename=validated.filename,
                content_type=validated.content_type,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                storage_path=str(stored.path),
            )
        except IntegrityError as exc:
            # Concurrent upload of the same bytes: the unique constraint is
            # the authoritative duplicate check.
            self._storage.delete(stored.path)
            raise DuplicateDocumentError(
                "This document has already been uploaded."
            ) from exc
        except Exception:
            self._storage.delete(stored.path)
            raise

        logger.info(
            "Document registered",
            extra={
                "document_id": document.id,
                "knowledge_base_id": knowledge_base.id,
                "owner_id": owner_id,
                "filename": document.filename,
                "size_bytes": document.size_bytes,
            },
        )
        return document
