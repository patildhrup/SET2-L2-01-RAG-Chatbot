"""Flat document endpoints (not nested under knowledge bases).

Documents are scoped to the user's active knowledge base, which can be
provided via query parameter or derived from the user's preferences.
"""

from __future__ import annotations

import logging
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
from app.db.models import KnowledgeBase
from app.schemas.document import (
    DocumentListResponse,
    DocumentRead,
    DocumentStats,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])


def _resolve_knowledge_base(
    knowledge_base_id: str | None,
    *,
    owner_id: str,
    knowledge_bases: KnowledgeBaseRepoDep,
) -> str:
    """Resolve knowledge base ID from explicit param or user's default."""
    if knowledge_base_id:
        kb = knowledge_bases.get(knowledge_base_id, owner_id=owner_id)
        if kb is None:
            raise NotFoundError("Knowledge base not found.")
        return knowledge_base_id

    # Fall back to first KB owned by user
    kbs = knowledge_bases.list(owner_id=owner_id, limit=1)
    if not kbs:
        raise NotFoundError("No knowledge base found. Create one first.")
    return kbs[0].id


@router.post(
    "/upload",
    response_model=DocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a PDF or TXT document",
)
def upload_document(
    background_tasks: BackgroundTasks,
    current_user: CurrentUserDep,
    service: IngestionServiceDep,
    session: DbSession,
    worker: IngestionWorkerDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    file: Annotated[UploadFile, File(description="PDF or TXT document")],
    knowledge_base_id: Annotated[str | None, Query(description="Target knowledge base ID")] = None,
):
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)

    document = service.register_upload(
        knowledge_base_id=kb_id,
        owner_id=current_user.owner_id,
        owner_key=current_user.storage_key,
        source=file.file,
        filename=file.filename,
        content_type=file.content_type,
        declared_size=file.size,
    )
    session.commit()
    background_tasks.add_task(
        worker.process,
        document_id=document.id,
        owner_id=current_user.owner_id,
    )

    logger.info(
        "Document upload accepted",
        extra={"document_id": document.id, "knowledge_base_id": kb_id, "owner_id": current_user.owner_id},
    )
    return document


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List documents in the active knowledge base",
)
def list_documents(
    current_user: CurrentUserDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    documents: DocumentRepoDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    knowledge_base_id: Annotated[str | None, Query(description="Filter by knowledge base ID")] = None,
) -> DocumentListResponse:
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)

    items = documents.list_for_owner(
        knowledge_base_id=kb_id,
        owner_id=current_user.owner_id,
        limit=limit,
        offset=offset,
    )
    total = documents.count_for_owner(
        knowledge_base_id=kb_id,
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
    document_id: str,
    current_user: CurrentUserDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    documents: DocumentRepoDep,
    knowledge_base_id: Annotated[str | None, Query(description="Knowledge base ID (optional if document_id is unique per user)")] = None,
):
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)

    document = documents.get_for_owner(
        document_id,
        knowledge_base_id=kb_id,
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
    document_id: str,
    current_user: CurrentUserDep,
    knowledge_bases: KnowledgeBaseRepoDep,
    documents: DocumentRepoDep,
    storage: DocumentStorageDep,
    vector_store: VectorStoreDep,
    session: DbSession,
    knowledge_base_id: Annotated[str | None, Query(description="Knowledge base ID")] = None,
) -> None:
    kb_id = _resolve_knowledge_base(knowledge_base_id, owner_id=current_user.owner_id, knowledge_bases=knowledge_bases)

    knowledge_base = knowledge_bases.get(kb_id, owner_id=current_user.owner_id)
    document = documents.get_for_owner(
        document_id,
        knowledge_base_id=kb_id,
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
        logger.warning(
            "Could not remove document vectors",
            extra={"document_id": document.id},
            exc_info=True,
        )

    if document.storage_path:
        try:
            storage.delete(document.storage_path)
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
        extra={"document_id": document_id, "knowledge_base_id": kb_id},
    )
    return None