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
from app.services.ingestion.storage import DocumentStorage
from app.services.ingestion.worker import IngestionWorker
from app.vectorstore.chroma import ChromaVectorStoreFactory, create_chroma_client

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    settings.ensure_directories()

    engine = create_engine(settings)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    if settings.db_auto_create:
        init_db(engine)

    # The embedder is lazy: constructing it does not load/download the model.
    embeddings = build_embeddings(settings)
    app.state.embeddings = embeddings
    chroma_client = create_chroma_client(settings.resolved_chroma_dir)
    app.state.chroma_client = chroma_client
    app.state.vector_store_factory = ChromaVectorStoreFactory(
        client=chroma_client,
        embeddings=embeddings,
    )

    pipeline = DocumentPipeline(
        extractor=TextExtractor(),
        chunker=TextChunker(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        ),
        vector_store=app.state.vector_store_factory,
        batch_size=settings.ingestion_batch_size,
    )
    app.state.ingestion_worker = IngestionWorker(
        session_factory=app.state.session_factory,
        pipeline=pipeline,
        storage=DocumentStorage(settings.resolved_uploads_dir),
    )

    logger.info(
        "Application started",
        extra={
            "environment": settings.environment,
            "version": settings.app_version,
        },
    )
    try:
        yield
    finally:
        engine.dispose()
        try:
            chroma_client.close()
        except Exception:
            logger.exception("Failed to close the vector store client")
        try:
            embeddings.close()
        except Exception:
            logger.exception("Failed to close the embedding service")
        logger.info("Application stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
        openapi_url=None if settings.environment == "production" else "/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings

    # Added first so CORS is the outermost of the two (it must decorate errors).
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials="*" not in settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
