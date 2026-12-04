"""Centralized embedding service for document ingestion and retrieval.

The service is built directly on HuggingFace ``sentence-transformers`` because
``langchain-huggingface`` is not installed in this environment. It implements
LangChain's ``Embeddings`` interface, so it can be injected into Chroma and any
other LangChain component without an adapter at the call site.

Design rules:

* One instance owns one model. The model is loaded lazily, once, behind a
  double-checked lock.
* Documents and queries go through the same ``_encode_batch`` path with the
  same model, device, normalization, and maximum sequence length.
* Inputs are embedded in explicit batches to bound peak memory.
* Model identity (name, revision, dimension, library version) is exposed via
  ``model_info`` and logged when the model is loaded.
* ``build_embeddings`` is the single factory to change when replacing the
  embedding backend. Any replacement only has to implement LangChain's
  ``Embeddings`` interface.
"""

from __future__ import annotations

import gc
import logging
import math
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from typing import TYPE_CHECKING, Any

import anyio.to_thread
from langchain_core.embeddings import Embeddings

from app.core.config import Settings
from app.core.exceptions import AppError

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

ModelLoader = Callable[[], "SentenceTransformer"]


class EmbeddingError(AppError):
    """Raised when model loading or vector generation fails."""

    status_code = 500
    code = "embedding_error"
    expose = False


@lru_cache(maxsize=1)
def _library_version() -> str:
    try:
        return package_version("sentence-transformers")
    except PackageNotFoundError:
        return "unknown"


@dataclass(frozen=True)
class EmbeddingModelInfo:
    """Observable identity of the configured embedding model."""

    name: str
    revision: str | None
    resolved_revision: str | None
    dimension: int | None
    device: str
    normalize: bool
    max_seq_length: int | None
    library: str = "sentence-transformers"
    library_version: str = field(default_factory=_library_version)

    @property
    def version(self) -> str | None:
        """Best available version: resolved commit, then configured revision."""
        return self.resolved_revision or self.revision

    def as_log_fields(self) -> dict[str, Any]:
        """Structured-log fields safe for the JSON formatter."""
        return {
            "embedding_model": self.name,
            "embedding_model_version": self.version,
            "embedding_model_revision": self.revision,
            "embedding_model_resolved_revision": self.resolved_revision,
            "embedding_dimension": self.dimension,
            "embedding_device": self.device,
            "embedding_normalize": self.normalize,
            "embedding_max_seq_length": self.max_seq_length,
            "embedding_library": self.library,
            "embedding_library_version": self.library_version,
        }


def _read_model_dimension(model: SentenceTransformer) -> int | None:
    for method_name in (
        "get_embedding_dimension",
        "get_sentence_embedding_dimension",
    ):
        method = getattr(model, method_name, None)
        if not callable(method):
            continue
        try:
            value = method()
        except Exception:
            logger.debug(
                "Embedding model dimension lookup failed",
                extra={"lookup": method_name},
                exc_info=True,
            )
            continue
        if value is None:
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _read_max_seq_length(model: SentenceTransformer) -> int | None:
    method = getattr(model, "get_max_seq_length", None)
    if callable(method):
        try:
            value = method()
        except Exception:
            logger.debug(
                "Embedding model max sequence length lookup failed",
                exc_info=True,
            )
        else:
            if value is not None:
                try:
                    return int(value)
                except (TypeError, ValueError):
                    pass

    value = getattr(model, "max_seq_length", None)
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _resolve_model_revision(
    model: SentenceTransformer,
    *,
    model_name: str | None = None,
    cache_dir: Path | None = None,
) -> str | None:
    """Return the HuggingFace commit hash/revision when the model exposes it."""
    try:
        card = getattr(model, "model_card_data", None)
        candidates = (
            getattr(card, "base_model_revision", None),
            getattr(getattr(model, "config", None), "_commit_hash", None),
            getattr(model, "revision", None),
        )
    except Exception:
        candidates = ()

    for value in candidates:
        if value:
            return str(value)

    try:
        auto_model = model[0].auto_model
    except Exception:
        auto_model = None
    if auto_model is not None:
        value = getattr(getattr(auto_model, "config", None), "_commit_hash", None)
        if value:
            return str(value)

    # transformers >= 5 no longer copies ``_commit_hash`` onto the config.
    # The local HuggingFace cache still knows which snapshot was resolved.
    return _resolve_cached_revision(model_name, cache_dir)


def _resolve_cached_revision(
    model_name: str | None, cache_dir: Path | None
) -> str | None:
    """Read the resolved snapshot commit from the local HuggingFace cache.

    This is a filesystem lookup only; it never touches the network. It is a
    best-effort fallback, so any failure returns ``None`` rather than breaking
    model loading.
    """
    if not model_name or "/" not in model_name:
        return None

    try:
        from huggingface_hub import scan_cache_dir
        from huggingface_hub.constants import HF_HUB_CACHE
    except Exception:
        logger.debug("huggingface_hub cache helpers are unavailable", exc_info=True)
        return None

    try:
        cache = scan_cache_dir(str(cache_dir) if cache_dir else HF_HUB_CACHE)
        repo = next(
            (
                candidate
                for candidate in cache.repos
                if candidate.repo_id == model_name
                and str(getattr(candidate.repo_type, "value", candidate.repo_type))
                == "model"
            ),
            None,
        )
    except Exception:
        logger.debug("HuggingFace cache scan failed", exc_info=True)
        return None

    if repo is None:
        return None

    main = repo.refs.get("main")
    if main is not None:
        return main.commit_hash

    revisions = sorted(
        repo.revisions, key=lambda revision: revision.last_modified, reverse=True
    )
    return revisions[0].commit_hash if revisions else None


class EmbeddingService(Embeddings):
    """Lazily loaded, LangChain-compatible embedding service.

    Both ``embed_documents`` and ``embed_query`` delegate to the same internal
    encoder, so model and preprocessing settings cannot diverge between
    ingestion and retrieval.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL_NAME,
        *,
        revision: str | None = None,
        device: str = "cpu",
        normalize: bool = True,
        batch_size: int = 32,
        expected_dimension: int | None = 384,
        max_seq_length: int | None = None,
        cache_dir: str | Path | None = None,
        local_files_only: bool = False,
        trust_remote_code: bool = False,
        show_progress: bool = False,
        model_loader: ModelLoader | None = None,
    ) -> None:
        model_name = model_name.strip()
        if not model_name:
            raise ValueError("model_name must not be empty")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        if expected_dimension is not None and expected_dimension <= 0:
            raise ValueError("expected_dimension must be positive")
        if max_seq_length is not None and max_seq_length <= 0:
            raise ValueError("max_seq_length must be positive")

        device = device.strip().lower()
        if not device:
            raise ValueError("device must not be empty")

        self._model_name = model_name
        self._revision = revision.strip() if revision and revision.strip() else None
        self._device = device
        self._normalize = bool(normalize)
        self._batch_size = batch_size
        self._expected_dimension = expected_dimension
        self._max_seq_length = max_seq_length
        self._cache_dir = Path(cache_dir).expanduser() if cache_dir else None
        self._local_files_only = bool(local_files_only)
        self._trust_remote_code = bool(trust_remote_code)
        self._show_progress = bool(show_progress)
        self._model_loader = model_loader

        self._model: SentenceTransformer | None = None
        self._info: EmbeddingModelInfo | None = None
        self._lock = threading.Lock()
        # PyTorch modules and tokenizers are not guaranteed to be safe for
        # concurrent inference. Serialize encode calls; callers still get
        # efficient batching inside each call.
        self._encode_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Lifecycle and model identity
    # ------------------------------------------------------------------
    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str | None:
        return self.model_info.version

    @property
    def device(self) -> str:
        return self._device

    @property
    def normalize(self) -> bool:
        return self._normalize

    @property
    def batch_size(self) -> int:
        return self._batch_size

    @property
    def dimension(self) -> int | None:
        return self.model_info.dimension

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def model_info(self) -> EmbeddingModelInfo:
        """Configured identity before load; resolved identity after load."""
        if self._info is not None:
            return self._info
        return EmbeddingModelInfo(
            name=self._model_name,
            revision=self._revision,
            resolved_revision=None,
            dimension=self._expected_dimension,
            device=self._device,
            normalize=self._normalize,
            max_seq_length=self._max_seq_length,
        )

    @property
    def model(self) -> SentenceTransformer:
        return self.load()

    def load(self) -> SentenceTransformer:
        """Load the model once, or return the existing instance."""
        if self._model is not None:
            return self._model

        with self._lock:
            if self._model is not None:
                return self._model

            try:
                model = self._create_model()
                info = self._build_info(model)
            except EmbeddingError:
                raise
            except Exception as exc:
                logger.exception(
                    "Failed to load embedding model",
                    extra={"embedding_model": self._model_name},
                )
                raise EmbeddingError(
                    "The embedding model could not be loaded."
                ) from exc

            self._model = model
            self._info = info
            logger.info(
                "Embedding model loaded",
                extra=info.as_log_fields(),
            )
            return model

    def close(self) -> None:
        """Release the model reference and optional CUDA cache."""
        with self._lock:
            model = self._model
            self._model = None

        if model is None:
            return

        del model
        gc.collect()
        try:
            import torch
        except Exception:
            pass
        else:
            try:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                logger.debug("CUDA cache cleanup failed", exc_info=True)

        logger.info(
            "Embedding model released",
            extra={"embedding_model": self._model_name},
        )

    def __enter__(self) -> EmbeddingService:
        self.load()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: Any,
    ) -> None:
        self.close()

    def _create_model(self) -> SentenceTransformer:
        if self._model_loader is not None:
            return self._model_loader()

        # Imported lazily: importing torch/sentence-transformers is expensive
        # and must not happen during module import or app startup.
        from sentence_transformers import SentenceTransformer

        kwargs: dict[str, Any] = {
            "device": None if self._device == "auto" else self._device,
            "revision": self._revision,
            "local_files_only": self._local_files_only,
            "trust_remote_code": self._trust_remote_code,
        }
        if self._cache_dir is not None:
            kwargs["cache_folder"] = str(self._cache_dir)
        return SentenceTransformer(self._model_name, **kwargs)

    def _build_info(self, model: SentenceTransformer) -> EmbeddingModelInfo:
        if self._max_seq_length is not None:
            try:
                model.max_seq_length = self._max_seq_length
            except Exception as exc:
                raise EmbeddingError(
                    "The configured maximum sequence length could not be applied."
                ) from exc

        model_dimension = _read_model_dimension(model)
        if (
            self._expected_dimension is not None
            and model_dimension is not None
            and self._expected_dimension != model_dimension
        ):
            logger.error(
                "Embedding dimension mismatch",
                extra={
                    "embedding_model": self._model_name,
                    "expected_dimension": self._expected_dimension,
                    "model_dimension": model_dimension,
                },
            )
            raise EmbeddingError(
                "The embedding model dimension does not match the "
                "configured dimension.",
                details={
                    "expected": self._expected_dimension,
                    "actual": model_dimension,
                },
            )

        name = getattr(model, "model_name_or_path", self._model_name)
        return EmbeddingModelInfo(
            name=str(name) if name else self._model_name,
            revision=self._revision,
            resolved_revision=_resolve_model_revision(
                model,
                model_name=self._model_name,
                cache_dir=self._cache_dir,
            ),
            dimension=model_dimension or self._expected_dimension,
            device=self._device,
            normalize=self._normalize,
            max_seq_length=self._max_seq_length or _read_max_seq_length(model),
        )

    # ------------------------------------------------------------------
    # LangChain Embeddings interface
    # ------------------------------------------------------------------
    def embed_documents(
        self,
        texts: list[str],
        *,
        batch_size: int | None = None,
    ) -> list[list[float]]:
        """Embed documents in bounded batches."""
        return self._embed(
            texts,
            batch_size=batch_size,
            operation="document",
        )

    def embed_query(self, text: str) -> list[float]:
        """Embed one query with the same model and preprocessing as documents."""
        self._validate_text(text, label="query")
        return self._embed([text], batch_size=None, operation="query")[0]

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        # Encoding is CPU/GPU-bound; keep it off the event loop.
        return await anyio.to_thread.run_sync(self.embed_documents, texts)

    async def aembed_query(self, text: str) -> list[float]:
        return await anyio.to_thread.run_sync(self.embed_query, text)

    # ------------------------------------------------------------------
    # Encoding internals
    # ------------------------------------------------------------------
    def _embed(
        self,
        texts: Sequence[str],
        *,
        batch_size: int | None,
        operation: str,
    ) -> list[list[float]]:
        if isinstance(texts, str) or not isinstance(texts, Sequence):
            raise TypeError("texts must be a sequence of strings.")
        if not texts:
            return []

        self._validate_texts(texts)
        effective_batch_size = self._resolve_batch_size(batch_size)
        vectors: list[list[float]] = []
        started = time.perf_counter()

        for start in range(0, len(texts), effective_batch_size):
            batch = list(texts[start : start + effective_batch_size])
            batch_vectors = self._encode_batch(batch)
            if len(batch_vectors) != len(batch):
                raise EmbeddingError(
                    "The embedding model returned an unexpected number of vectors."
                )
            vectors.extend(batch_vectors)

        self._validate_dimensions(vectors)
        logger.debug(
            "Embedding generated",
            extra={
                "embedding_model": self._model_name,
                "embedding_operation": operation,
                "embedding_count": len(vectors),
                "embedding_batch_size": effective_batch_size,
                "embedding_duration_ms": round(
                    (time.perf_counter() - started) * 1000, 2
                ),
            },
        )
        return vectors

    def _encode_batch(self, batch: list[str]) -> list[list[float]]:
        model = self.model
        try:
            with self._encode_lock:
                raw = model.encode(
                    batch,
                    batch_size=len(batch),
                    normalize_embeddings=self._normalize,
                    convert_to_numpy=True,
                    show_progress_bar=self._show_progress,
                )
        except Exception as exc:
            logger.exception(
                "Embedding generation failed",
                extra={
                    "embedding_model": self._model_name,
                    "embedding_batch_size": len(batch),
                },
            )
            raise EmbeddingError("Embedding generation failed.") from exc

        vectors = raw.tolist() if hasattr(raw, "tolist") else list(raw)
        if not isinstance(vectors, list):
            vectors = list(vectors)
        return [self._coerce_vector(vector) for vector in vectors]

    @staticmethod
    def _coerce_vector(vector: Any) -> list[float]:
        try:
            values = [float(value) for value in vector]
        except (TypeError, ValueError) as exc:
            raise EmbeddingError(
                "The embedding model returned a non-numeric vector."
            ) from exc

        if not values:
            raise EmbeddingError("The embedding model returned an empty vector.")
        if not all(math.isfinite(value) for value in values):
            raise EmbeddingError(
                "The embedding model returned a non-finite value."
            )
        return values

    def _validate_dimensions(self, vectors: list[list[float]]) -> None:
        if not vectors:
            return

        expected = self._expected_dimension or self.model_info.dimension
        if expected is None:
            expected = len(vectors[0])
            with self._lock:
                if self._info is not None and self._info.dimension is None:
                    self._info = replace(self._info, dimension=expected)
            logger.info(
                "Embedding dimension resolved",
                extra={
                    "embedding_model": self._model_name,
                    "embedding_dimension": expected,
                },
            )

        for index, vector in enumerate(vectors):
            if len(vector) != expected:
                logger.error(
                    "Embedding dimension mismatch",
                    extra={
                        "embedding_model": self._model_name,
                        "expected_dimension": expected,
                        "actual_dimension": len(vector),
                        "vector_index": index,
                    },
                )
                raise EmbeddingError(
                    "The embedding model returned an unexpected vector dimension.",
                    details={"expected": expected, "actual": len(vector)},
                )

    def _resolve_batch_size(self, batch_size: int | None) -> int:
        if batch_size is None:
            return self._batch_size
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        return batch_size

    @classmethod
    def _validate_texts(cls, texts: Sequence[str]) -> None:
        for index, text in enumerate(texts):
            cls._validate_text(text, label=f"texts[{index}]")

    @staticmethod
    def _validate_text(text: str, *, label: str) -> None:
        if not isinstance(text, str):
            raise TypeError(f"{label} must be a string.")
        if not text.strip():
            raise ValueError(f"{label} must not be empty or whitespace-only.")


def build_embeddings(settings: Settings) -> EmbeddingService:
    """Build the application embedding service from typed settings."""
    service = EmbeddingService(
        model_name=settings.embedding_model,
        revision=settings.embedding_model_revision,
        device=settings.embedding_device,
        normalize=settings.embedding_normalize,
        batch_size=settings.embedding_batch_size,
        expected_dimension=settings.embedding_dimension,
        max_seq_length=settings.embedding_max_seq_length,
        cache_dir=settings.embedding_cache_dir,
        local_files_only=settings.embedding_local_files_only,
        trust_remote_code=settings.embedding_trust_remote_code,
        show_progress=settings.embedding_show_progress,
    )
    logger.info(
        "Embedding service configured",
        extra=service.model_info.as_log_fields(),
    )
    return service
