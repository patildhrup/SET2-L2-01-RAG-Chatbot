"""Database engine and session factory construction.

Framework-agnostic on purpose: FastAPI dependency wiring lives in
``app.api.deps``.
"""

from __future__ import annotations

from sqlalchemy import create_engine as sa_create_engine
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


def create_engine(settings: Settings) -> Engine:
    """Build the SQLAlchemy engine for the configured database."""
    url = settings.resolved_database_url
    kwargs: dict[str, object] = {"pool_pre_ping": True, "future": True}

    if url.startswith("sqlite"):
        # FastAPI runs sync dependencies in a worker thread; SQLite connections
        # must therefore be usable across threads.
        kwargs["connect_args"] = {"check_same_thread": False}

    engine = sa_create_engine(url, **kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


def init_db(engine: Engine) -> None:
    """Create tables for local development.

    Production deployments should replace this with Alembic migrations; the
    call is gated by ``DB_AUTO_CREATE``.
    """
    from app.db import models  # noqa: F401  (registers metadata)
    from app.db.base import Base

    Base.metadata.create_all(bind=engine)
