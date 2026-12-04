"""Document upload and status endpoints.

Routes stay thin: validate transport input, delegate to ``IngestionService``,
and schedule ``IngestionWorker.process`` after the response is sent. No SQL,
no Chroma, and no text processing happen here.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Query, UploadFile, status

from app.api.deps import (
    CurrentUserDep,
    DbSession,
    DocumentRepoDep,
    IngestionServiceDep,
    IngestionWorkerDep,
    KnowledgeBaseRepoDep,
)
from app.core.exceptions import NotFoundError
from app.db.models import Document
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.schemas.document import DocumentListResponse, DocumentRead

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
) -> None:
    if knowledge_bases.get(knowledge_base_id, owner_id=owner_id) is None:
        raise NotFoundError("Knowledge base not found.")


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
