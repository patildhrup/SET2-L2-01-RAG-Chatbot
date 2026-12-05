"""Document upload and status endpoints.

Routes stay thin: validate transport input, delegate to ``IngestionService``,
and schedule ``IngestionWorker.process`` after the response is sent. No SQL,
no Chroma, and no text processing happen here.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Query, UploadFile, status

from app.api.deps import (
    CurrentUserDep,
    DbSession,
    DocumentRepoDep,
    DocumentStorageDep,
    IngestionServiceDep,
    IngestionWorkerDep,
    KnowledgeBaseRepoDep,
    VectorStoreDep,
)
from app.core.enums import DocumentStatus
from app.core.exceptions import NotFoundError
from app.db.models import Document, KnowledgeBase
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.schemas.document import (
    DocumentListResponse,
    DocumentRead,
    DocumentStats,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/knowledge-bases/{knowledge_base_id}/documents",
    tags=["documents"],
)


def _require_knowledge_base(
    knowledge_base_id: str,
    *,
    owner_id: str,
    knowledge_bases: KnowledgeBaseRepository,
) -> KnowledgeBase:
    knowledge_base = knowledge_bases.get(
        knowledge_base_id, owner_id=owner_id
    )
    if knowledge_base is None:
        raise NotFoundError("Knowledge base not found.")
    return knowledge_base


@router.post(
    "",
    response_model=DocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a PDF or TXT document",
)
def upload_document(
    knowledge_base_id: str,
    background_tasks: BackgroundTasks,
    current_user: CurrentUserDep,
    service: IngestionServiceDep,
    session: DbSession,
    worker: IngestionWorkerDep,
    file: Annotated[UploadFile, File(description="PDF or TXT document")],
) -> Document:
    document = service.register_upload(
        knowledge_base_id=knowledge_base_id,
        owner_id=current_user.owner_id,
        owner_key=current_user.storage_key,
        source=file.file,
        filename=file.filename,
        content_type=file.content_type,
        declared_size=file.size,
    )
    # Commit before scheduling: the worker uses its own session and must see
    # the row. Heavy work runs after the response has been sent.
    session.commit()
    background_tasks.add_task(
        worker.process,
        document_id=document.id,
        owner_id=current_user.owner_id,
    )

    logger.info(
        "Document upload accepted",
        extra={
            "document_id": document.id,
            "knowledge_base_id": knowledge_base_id,
            "owner_id": current_user.owner_id,
        },
    )
    return document


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List documents in a knowledge base",
)
def list_documents(
    knowledge_base_id: str,
    current_user: CurrentUserDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    documents: DocumentRepoDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentListResponse:
    _require_knowledge_base(
        knowledge_base_id,
        owner_id=current_user.owner_id,
        knowledge_bases=knowledge_bases,
    )
    items = documents.list_for_owner(
        knowledge_base_id=knowledge_base_id,
        owner_id=current_user.owner_id,
        limit=limit,
        offset=offset,
    )
    total = documents.count_for_owner(
        knowledge_base_id=knowledge_base_id,
        owner_id=current_user.owner_id,
    )
    return DocumentListResponse(
        items=[DocumentRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/stats",
    response_model=DocumentStats,
    summary="Count documents by processing state",
)
def document_stats(
    knowledge_base_id: str,
    current_user: CurrentUserDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    documents: DocumentRepoDep,
) -> DocumentStats:
    _require_knowledge_base(
        knowledge_base_id,
        owner_id=current_user.owner_id,
        knowledge_bases=knowledge_bases,
    )
    counts = documents.count_by_status(
        knowledge_base_id=knowledge_base_id,
        owner_id=current_user.owner_id,
    )
    total = sum(counts.values())
    return DocumentStats(
        total=total,
        uploaded=counts.get(DocumentStatus.UPLOADED, 0),
        processing=counts.get(DocumentStatus.PROCESSING, 0),
        completed=counts.get(DocumentStatus.COMPLETED, 0),
        failed=counts.get(DocumentStatus.FAILED, 0),
    )


@router.get(
    "/{document_id}",
    response_model=DocumentRead,
    summary="Get one document and its processing state",
)
def get_document(
    knowledge_base_id: str,
    document_id: str,
    current_user: CurrentUserDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    documents: DocumentRepoDep,
) -> Document:
    _require_knowledge_base(
        knowledge_base_id,
        owner_id=current_user.owner_id,
        knowledge_bases=knowledge_bases,
    )
    document = documents.get_for_owner(
        document_id,
        knowledge_base_id=knowledge_base_id,
        owner_id=current_user.owner_id,
    )
    if document is None:
        raise NotFoundError("Document not found.")
    return document


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document, its file, and its vectors",
)
def delete_document(
    knowledge_base_id: str,
    document_id: str,
    current_user: CurrentUserDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    documents: DocumentRepoDep,
    storage: DocumentStorageDep,
    vector_store: VectorStoreDep,
    session: DbSession,
) -> None:
    knowledge_base = _require_knowledge_base(
        knowledge_base_id,
        owner_id=current_user.owner_id,
        knowledge_bases=knowledge_bases,
    )
    document = documents.get_for_owner(
        document_id,
        knowledge_base_id=knowledge_base_id,
        owner_id=current_user.owner_id,
    )
    if document is None:
        raise NotFoundError("Document not found.")

    try:
        collection = vector_store.for_collection(
            knowledge_base.vector_collection, create=False
        )
        existing = collection.get(where={"document_id": document.id})
        vector_ids = existing.get("ids") or []
        if vector_ids:
            collection.delete(ids=vector_ids)
    except Exception:
        # A missing collection means there is nothing to remove.
        logger.warning(
            "Could not remove document vectors",
            extra={"document_id": document.id},
            exc_info=True,
        )

    if document.storage_path:
        try:
            storage.delete(Path(document.storage_path))
        except Exception:
            logger.warning(
                "Could not remove stored document file",
                extra={"document_id": document.id},
                exc_info=True,
            )

    documents.delete(document)
    session.commit()
    logger.info(
        "Document deleted",
        extra={
            "document_id": document_id,
            "knowledge_base_id": knowledge_base_id,
        },
    )
    return None
