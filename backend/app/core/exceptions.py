"""Application-level exception hierarchy.

Services and repositories raise these errors instead of HTTP exceptions. The
API layer maps them to a consistent JSON error envelope, which keeps the
domain code independent from FastAPI.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for expected application failures."""

    status_code: int = 500
    code: str = "internal_error"
    expose: bool = True

    def __init__(
        self,
        message: str,
        *,
        details: Any | None = None,
        headers: dict[str, str] | None = None,
        expose: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
        self.headers = headers
        if expose is not None:
            self.expose = expose


class BadRequestError(AppError):
    status_code = 400
    code = "bad_request"


class ValidationError(BadRequestError):
    code = "validation_error"


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    code = "unsupported_media_type"


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"


class ConfigurationError(AppError):
    """A required setting is missing or invalid; never expose details."""

    status_code = 500
    code = "configuration_error"
    expose = False


class UpstreamServiceError(AppError):
    """A third-party provider (NVIDIA, HuggingFace, ...) failed."""

    status_code = 502
    code = "upstream_service_error"


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "service_unavailable"
