"""FastAPI dependency wiring.

Routes depend on these aliases rather than constructing services themselves.
Tests can replace any provider with ``app.dependency_overrides``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from langchain_core.language_models import BaseChatModel
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import CurrentUser, get_current_user
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.services.embeddings import EmbeddingService
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import DocumentStorage
from app.services.ingestion.validation import UploadValidator
from app.services.ingestion.worker import IngestionWorker
from app.services.llm import build_chat_model
from app.vectorstore.chroma import ChromaVectorStoreFactory


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db_session(request: Request) -> Iterator[Session]:
    """Request-scoped session with a commit/rollback unit of work."""
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_embeddings(request: Request) -> EmbeddingService:
    return request.app.state.embeddings


def get_vector_store(request: Request) -> ChromaVectorStoreFactory:
    return request.app.state.vector_store_factory


def get_knowledge_base_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> KnowledgeBaseRepository:
    return KnowledgeBaseRepository(session)


def get_document_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> DocumentRepository:
    return DocumentRepository(session)


def get_upload_validator(
    settings: Annotated[Settings, Depends(get_settings)],
) -> UploadValidator:
    return UploadValidator(max_bytes=settings.max_upload_mb * 1024 * 1024)


def get_document_storage(
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentStorage:
    return DocumentStorage(settings.resolved_uploads_dir)


def get_ingestion_service(
    knowledge_bases: Annotated[
        KnowledgeBaseRepository, Depends(get_knowledge_base_repository)
    ],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    validator: Annotated[UploadValidator, Depends(get_upload_validator)],
    storage: Annotated[DocumentStorage, Depends(get_document_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IngestionService:
    return IngestionService(
        knowledge_bases=knowledge_bases,
        documents=documents,
        validator=validator,
        storage=storage,
        max_upload_bytes=settings.max_upload_mb * 1024 * 1024,
    )


def get_ingestion_worker(request: Request) -> IngestionWorker:
    return request.app.state.ingestion_worker


def get_chat_model(
    settings: Annotated[Settings, Depends(get_settings)],
) -> BaseChatModel:
    return build_chat_model(settings)


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSession = Annotated[Session, Depends(get_db_session)]
CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
EmbeddingsDep = Annotated[EmbeddingService, Depends(get_embeddings)]
VectorStoreDep = Annotated[ChromaVectorStoreFactory, Depends(get_vector_store)]
KnowledgeBaseRepoDep = Annotated[
    KnowledgeBaseRepository, Depends(get_knowledge_base_repository)
]
DocumentRepoDep = Annotated[DocumentRepository, Depends(get_document_repository)]
IngestionServiceDep = Annotated[IngestionService, Depends(get_ingestion_service)]
IngestionWorkerDep = Annotated[IngestionWorker, Depends(get_ingestion_worker)]
ChatModelDep = Annotated[BaseChatModel, Depends(get_chat_model)]
