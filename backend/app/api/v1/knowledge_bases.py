"""Knowledge-base endpoints."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import (
    CurrentUserDep,
    DbSession,
    KnowledgeBaseServiceDep,
)
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseListResponse,
    KnowledgeBaseRead,
)

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])


@router.get(
    "",
    response_model=KnowledgeBaseListResponse,
    summary="List the current user's knowledge bases",
)
def list_knowledge_bases(
    current_user: CurrentUserDep,
    service: KnowledgeBaseServiceDep,
) -> KnowledgeBaseListResponse:
    items = service.list(owner_id=current_user.owner_id)
    return KnowledgeBaseListResponse(
        items=[KnowledgeBaseRead.model_validate(item) for item in items],
        total=len(items),
    )


@router.post(
    "",
    response_model=KnowledgeBaseRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a knowledge base",
)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    current_user: CurrentUserDep,
    service: KnowledgeBaseServiceDep,
    session: DbSession,
) -> KnowledgeBaseRead:
    knowledge_base = service.create(
        owner_id=current_user.owner_id,
        name=payload.name,
        description=payload.description,
    )
    session.commit()
    return KnowledgeBaseRead.model_validate(knowledge_base)


@router.get(
    "/{knowledge_base_id}",
    response_model=KnowledgeBaseRead,
    summary="Read one knowledge base",
)
def get_knowledge_base(
    knowledge_base_id: str,
    current_user: CurrentUserDep,
    service: KnowledgeBaseServiceDep,
) -> KnowledgeBaseRead:
    knowledge_base = service.get(
        knowledge_base_id, owner_id=current_user.owner_id
    )
    return KnowledgeBaseRead.model_validate(knowledge_base)


@router.delete(
    "/{knowledge_base_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a knowledge base and its vectors",
)
def delete_knowledge_base(
    knowledge_base_id: str,
    current_user: CurrentUserDep,
    service: KnowledgeBaseServiceDep,
    session: DbSession,
) -> None:
    service.delete(knowledge_base_id, owner_id=current_user.owner_id)
    session.commit()
    return None
