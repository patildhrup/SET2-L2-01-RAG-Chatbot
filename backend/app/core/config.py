"""Typed application settings loaded from the environment.

This module is the single source of truth for configuration. It has no
dependencies on FastAPI, the database, or any service so that every layer can
import it without creating cycles.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# app/core/config.py -> backend/
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Environment-backed settings.

    Values are read from real environment variables first, then from
    ``backend/.env``. Unknown variables are ignored so the same ``.env`` can be
    shared with tooling.
    """

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application -----------------------------------------------------
    app_name: str = "RAG Chatbot API"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Comma-separated values or a JSON array, e.g.
    # CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # --- Logging ---------------------------------------------------------
    log_level: str = "INFO"
    log_json: bool = False

    # --- Persistence (SQLite by default) ---------------------------------
    # Optional override. If omitted, local SQLite at backend/data/app.db is used.
    database_url: str | None = None
    # Connection pool settings (used for non-SQLite engines)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_pool_recycle: int = Field(default=1800, ge=60, le=7200)
    db_auto_create: bool = True  # Safe for local SQLite bootstrap

    # Local data / file storage
    data_dir: Path = BACKEND_DIR / "data"
    uploads_dir: Path | None = None
    chroma_dir: Path | None = None
    storage_backend: Literal["local", "supabase"] = "local"

    # --- Supabase Storage (file storage only) ----------------------------
    supabase_url: str | None = None
    supabase_key: SecretStr | None = None
    supabase_secret: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    supabase_storage_bucket: str = "documents"

    # --- Firebase Auth (authentication only) -----------------------------
    firebase_credentials_file: Path | None = None
    firebase_credentials_json: SecretStr | None = None

    # --- Embeddings ------------------------------------------------------
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_model_revision: str | None = None
    embedding_device: str = "cpu"
    embedding_batch_size: int = Field(default=32, ge=1, le=512)
    embedding_normalize: bool = True
    # all-MiniLM-L6-v2 produces 384-dimensional vectors. Set this to the new
    # value whenever EMBEDDING_MODEL is replaced.
    embedding_dimension: int | None = Field(default=384, ge=1, le=8192)
    embedding_max_seq_length: int | None = Field(default=None, ge=8, le=8192)
    embedding_cache_dir: Path | None = None
    embedding_local_files_only: bool = False
    embedding_trust_remote_code: bool = False
    embedding_show_progress: bool = False

    # --- Authentication --------------------------------------------------
    # HMAC secret for signed access tokens. Override in every deployment.
    auth_secret_key: SecretStr = SecretStr("dev-only-change-me")
    auth_token_ttl_minutes: int = Field(default=1440, ge=5, le=43200)
    auth_password_min_length: int = Field(default=8, ge=8, le=128)
    # Local development seam: keep accepting X-User-Id when enabled.
    auth_allow_legacy_header: bool = True
    # Firebase (used for /auth/firebase and bearer token verification)
    firebase_api_key: SecretStr | None = None
    firebase_project_id: str | None = None

    # --- LLM -------------------------------------------------------------
    nvidia_api_key: SecretStr | None = None
    nvidia_model: str = "meta/llama-3.1-8b-instruct"
    nvidia_base_url: str | None = None
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=1024, ge=64, le=8192)
    llm_timeout_seconds: float = Field(default=30.0, ge=1.0, le=300.0)
    llm_max_retries: int = Field(default=2, ge=0, le=6)
    llm_retry_backoff_seconds: float = Field(default=0.5, ge=0.0, le=30.0)
    llm_retry_max_backoff_seconds: float = Field(default=8.0, ge=0.0, le=120.0)
    chat_history_messages: int = Field(default=12, ge=0, le=100)

    # --- Retrieval / ingestion ------------------------------------------
    retrieval_top_k: int = Field(default=4, ge=1, le=50)
    retrieval_fetch_k: int = Field(default=20, ge=1, le=100)
    retrieval_score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    retrieval_use_mmr: bool = False
    retrieval_mmr_lambda: float = Field(default=0.5, ge=0.0, le=1.0)
    retrieval_min_chunks: int = Field(default=1, ge=0, le=20)
    rag_max_context_chars: int = Field(default=12000, ge=1000, le=100000)
    rag_max_history_messages: int = Field(default=12, ge=0, le=100)
    rag_max_question_chars: int = Field(default=4000, ge=10, le=20000)
    chunk_size: int = Field(default=1000, ge=100, le=8000)
    chunk_overlap: int = Field(default=150, ge=0)
    max_upload_mb: int = Field(default=25, ge=1, le=512)
    ingestion_batch_size: int = Field(default=64, ge=1, le=512)

    # --- Validators ------------------------------------------------------
    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                return json.loads(raw)
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def _normalize_prefix(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("API_V1_PREFIX must not be empty")
        return "/" + value.strip("/")

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        value = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if value not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return value

    @field_validator("embedding_model")
    @classmethod
    def _normalize_embedding_model(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("EMBEDDING_MODEL must not be empty")
        return value

    @field_validator("embedding_device")
    @classmethod
    def _normalize_embedding_device(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("EMBEDDING_DEVICE must not be empty")
        return value

    @field_validator(
        "data_dir",
        "uploads_dir",
        "chroma_dir",
        "embedding_cache_dir",
        mode="before",
    )
    @classmethod
    def _expand_paths(cls, value: object) -> object:
        if value is None or value == "":
            return None
        return Path(value).expanduser()

    @model_validator(mode="after")
    def _validate_chunking(self) -> Settings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        return self

    @model_validator(mode="after")
    def _validate_auth(self) -> Settings:
        if self.environment == "production":
            if self.auth_allow_legacy_header:
                raise ValueError(
                    "AUTH_ALLOW_LEGACY_HEADER must be false in production"
                )
            if (
                self.auth_secret_key.get_secret_value()
                == "dev-only-change-me"
            ):
                raise ValueError(
                    "AUTH_SECRET_KEY must be configured in production"
                )
        return self

    # --- Derived paths ---------------------------------------------------
    @property
    def resolved_uploads_dir(self) -> Path:
        return self.uploads_dir or self.data_dir / "uploads"

    @property
    def resolved_chroma_dir(self) -> Path:
        return self.chroma_dir or self.data_dir / "chroma"

    @property
    def resolved_sqlite_path(self) -> Path:
        # Legacy property for SQLite development; uses data_dir
        return self.data_dir / "app.db"

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        # Default to local SQLite for development only
        return f"sqlite+pysqlite:///{self.resolved_sqlite_path.as_posix()}"

    def ensure_directories(self) -> None:
        """Create local directories required by the SQLite/Chroma setup."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.resolved_uploads_dir.mkdir(parents=True, exist_ok=True)
        self.resolved_chroma_dir.mkdir(parents=True, exist_ok=True)
        if not self.database_url or self.database_url.startswith("sqlite"):
            self.resolved_sqlite_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton.

    Tests that need different settings should either clear this cache or pass
    an explicit ``Settings`` instance to ``create_app``.
    """
    return Settings()

