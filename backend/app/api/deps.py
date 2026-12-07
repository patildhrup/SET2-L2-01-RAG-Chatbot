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
from app.core.exceptions import ConfigurationError, ServiceUnavailableError
from app.core.security import CurrentUser, get_current_user
from app.db.repositories.chat import (
    ChatMessageRepository,
    ChatSessionRepository,
)
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.db.repositories.refresh_tokens import RefreshTokenRepository
from app.db.repositories.users import UserRepository
from app.services.auth import AuthService
from app.services.chat import ChatService
from app.services.embeddings import EmbeddingService
from app.services.generation import GenerationService
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import (
    DocumentStorage,
    LocalDocumentStorage,
    SupabaseDocumentStorage,
)
from app.services.ingestion.validation import UploadValidator
from app.services.ingestion.worker import IngestionWorker
from app.services.knowledge_bases import KnowledgeBaseService
from app.services.llm import build_chat_model
from app.services.rag import RagOrchestrationService
from app.services.retrieval import RetrievalService
from app.vectorstore.chroma import ChromaVectorStoreFactory


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_session_factory(request: Request) -> sessionmaker[Session]:
    return request.app.state.session_factory


def get_db_session(
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)]
) -> Iterator[Session]:
    """Request-scoped session with a commit/rollback unit of work."""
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


def get_user_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> UserRepository:
    return UserRepository(session)


def get_knowledge_base_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> KnowledgeBaseRepository:
    return KnowledgeBaseRepository(session)


def get_document_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> DocumentRepository:
    return DocumentRepository(session)


def get_chat_session_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> ChatSessionRepository:
    return ChatSessionRepository(session)


def get_chat_message_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> ChatMessageRepository:
    return ChatMessageRepository(session)


def get_refresh_token_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> RefreshTokenRepository:
    return RefreshTokenRepository(session)


def get_auth_service(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    knowledge_bases: Annotated[KnowledgeBaseRepository, Depends(get_knowledge_base_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(
        users=users,
        knowledge_bases=knowledge_bases,
        settings=settings,
    )


def get_knowledge_base_service(
    knowledge_bases: Annotated[KnowledgeBaseRepository, Depends(get_knowledge_base_repository)],
    vector_store: Annotated[ChromaVectorStoreFactory, Depends(get_vector_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeBaseService:
    return KnowledgeBaseService(
        knowledge_bases=knowledge_bases,
        vector_store=vector_store,
        settings=settings,
    )


def get_retrieval_service(
    vector_store: Annotated[ChromaVectorStoreFactory, Depends(get_vector_store)],
    embeddings: Annotated[EmbeddingService, Depends(get_embeddings)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RetrievalService:
    return RetrievalService(
        vector_store=vector_store,
        embeddings=embeddings,
        default_top_k=settings.retrieval_top_k,
        default_score_threshold=settings.retrieval_score_threshold,
        default_fetch_k=settings.retrieval_fetch_k,
        default_mmr_lambda=settings.retrieval_mmr_lambda,
    )


def get_chat_model(
    settings: Annotated[Settings, Depends(get_settings)],
) -> BaseChatModel:
    try:
        return build_chat_model(settings)
    except ConfigurationError as exc:
        raise ServiceUnavailableError(
            "Chat generation is not configured on this server."
        ) from exc


def get_generation_service(
    model: Annotated[BaseChatModel, Depends(get_chat_model)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GenerationService:
    return GenerationService(model=model, settings=settings)


def get_rag_service(
    retrieval: Annotated[RetrievalService, Depends(get_retrieval_service)],
    generation: Annotated[GenerationService, Depends(get_generation_service)],
    knowledge_bases: Annotated[KnowledgeBaseRepository, Depends(get_knowledge_base_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RagOrchestrationService:
    return RagOrchestrationService(
        retrieval=retrieval,
        generation=generation,
        knowledge_bases=knowledge_bases,
        settings=settings,
    )


def get_chat_service(
    sessions: Annotated[ChatSessionRepository, Depends(get_chat_session_repository)],
    messages: Annotated[ChatMessageRepository, Depends(get_chat_message_repository)],
    knowledge_bases: Annotated[KnowledgeBaseRepository, Depends(get_knowledge_base_repository)],
    rag: Annotated[RagOrchestrationService, Depends(get_rag_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ChatService:
    return ChatService(
        sessions=sessions,
        messages=messages,
        knowledge_bases=knowledge_bases,
        rag=rag,
        settings=settings,
    )


def get_upload_validator(
    settings: Annotated[Settings, Depends(get_settings)],
) -> UploadValidator:
    return UploadValidator(max_bytes=settings.max_upload_mb * 1024 * 1024)


def get_document_storage(
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentStorage:
    if settings.storage_backend == "supabase":
        key = (
            settings.supabase_service_role_key.get_secret_value().strip()
            if settings.supabase_service_role_key
            else ""
        )
        if not key and settings.supabase_key:
            key = settings.supabase_key.get_secret_value().strip()
        return SupabaseDocumentStorage(
            base_url=(settings.supabase_url or "").strip(),
            api_key=key,
            bucket=settings.supabase_storage_bucket,
            cache_root=settings.resolved_uploads_dir,
        )
    return LocalDocumentStorage(settings.resolved_uploads_dir)


def get_ingestion_service(
    knowledge_bases: Annotated[KnowledgeBaseRepository, Depends(get_knowledge_base_repository)],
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


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSession = Annotated[Session, Depends(get_db_session)]
CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
EmbeddingsDep = Annotated[EmbeddingService, Depends(get_embeddings)]
VectorStoreDep = Annotated[ChromaVectorStoreFactory, Depends(get_vector_store)]
KnowledgeBaseRepoDep = Annotated[KnowledgeBaseRepository, Depends(get_knowledge_base_repository)]
DocumentRepoDep = Annotated[DocumentRepository, Depends(get_document_repository)]
UserRepoDep = Annotated[UserRepository, Depends(get_user_repository)]
DocumentStorageDep = Annotated[DocumentStorage, Depends(get_document_storage)]
IngestionServiceDep = Annotated[IngestionService, Depends(get_ingestion_service)]
IngestionWorkerDep = Annotated[IngestionWorker, Depends(get_ingestion_worker)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
KnowledgeBaseServiceDep = Annotated[KnowledgeBaseService, Depends(get_knowledge_base_service)]
ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
ChatModelDep = Annotated[BaseChatModel, Depends(get_chat_model)]
GenerationServiceDep = Annotated[GenerationService, Depends(get_generation_service)]
RagServiceDep = Annotated[RagOrchestrationService, Depends(get_rag_service)]
