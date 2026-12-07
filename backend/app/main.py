"""Application factory and lifespan wiring."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import create_engine, create_session_factory, init_db
from app.services.embeddings import build_embeddings
from app.services.ingestion.chunking import TextChunker
from app.services.ingestion.extraction import TextExtractor
from app.services.ingestion.pipeline import DocumentPipeline
from app.services.ingestion.storage import LocalDocumentStorage, SupabaseDocumentStorage
from app.services.ingestion.worker import IngestionWorker
from app.vectorstore.chroma import ChromaVectorStoreFactory, create_chroma_client

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    settings.ensure_directories()

    # Database engine and session factory
    engine = create_engine(settings)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    # Create tables if auto-create is enabled (development only)
    if settings.db_auto_create:
        init_db(engine)

    # Embeddings and vector store
    embeddings = build_embeddings(settings)
    chroma_client = create_chroma_client(settings.resolved_chroma_dir)
    app.state.embeddings = embeddings
    app.state.chroma_client = chroma_client
    app.state.vector_store_factory = ChromaVectorStoreFactory(
        chroma_client, embeddings
    )

    # Ingestion pipeline and worker
    pipeline = DocumentPipeline(
        extractor=TextExtractor(),
        chunker=TextChunker(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        ),
        vector_store=app.state.vector_store_factory,
        batch_size=settings.embedding_batch_size,
    )
    if settings.storage_backend == "supabase":
        key = (
            settings.supabase_service_role_key.get_secret_value().strip()
            if settings.supabase_service_role_key
            else ""
        )
        if not key and settings.supabase_secret:
            key = settings.supabase_secret.get_secret_value().strip()
        if not key and settings.supabase_key:
            key = settings.supabase_key.get_secret_value().strip()
        storage = SupabaseDocumentStorage(
            base_url=(settings.supabase_url or "").strip(),
            api_key=key,
            bucket=settings.supabase_storage_bucket,
            cache_root=settings.resolved_uploads_dir,
        )
    else:
        storage = LocalDocumentStorage(settings.resolved_uploads_dir)

    app.state.ingestion_worker = IngestionWorker(
        session_factory=app.state.session_factory,
        pipeline=pipeline,
        storage=storage,
    )

    logger.info(
        "Application ready",
        extra={
            "environment": settings.environment,
            "database_url": settings.database_url or "sqlite (dev)",
            "chroma_dir": str(settings.resolved_chroma_dir),
            "embedding_model": settings.embedding_model,
        },
    )
    yield

    # Cleanup
    engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create a configured FastAPI application.

    ``settings`` is injectable so tests can use an isolated environment.
    """
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings

    register_exception_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware)

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
