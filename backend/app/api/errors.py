"""Centralized exception-to-HTTP translation.

Every error response has the same envelope::

    {"error": {"code": "...", "message": "...", "details": ..., "request_id": "..."}}

Internal details and stack traces are logged, never returned.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError
from app.core.logging import get_request_id

logger = logging.getLogger(__name__)

_CODE_BY_STATUS: dict[int, str] = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    502: "upstream_service_error",
    503: "service_unavailable",
}


def _json_safe(value: Any) -> Any:
    if value is None:
        return None
    try:
        return jsonable_encoder(value)
    except Exception:
        return str(value)


def _request_id(request: Request) -> str:
    """Read the id from scope state first; the contextvar may be reset already."""
    value = getattr(request.state, "request_id", None)
    return value or get_request_id()


def _error_response(
    *,
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: Any | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": _json_safe(details),
                "request_id": _request_id(request),
            }
        },
        headers=headers,
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    log = logger.error if exc.status_code >= 500 else logger.warning
    log(
        "%s %s -> %s (%s): %s",
        request.method,
        request.url.path,
        exc.status_code,
        exc.code,
        exc.message,
        exc_info=exc if exc.status_code >= 500 else None,
        extra={"request_id": _request_id(request)},
    )
    return _error_response(
        request=request,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message if exc.expose else "Internal server error.",
        details=exc.details if exc.expose else None,
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "loc": [str(part) for part in error.get("loc", ())],
            "msg": error.get("msg", "Invalid value."),
            "type": error.get("type", "value_error"),
        }
        for error in exc.errors()
    ]
    logger.warning(
        "%s %s -> 422 (validation_error): %d issue(s)",
        request.method,
        request.url.path,
        len(details),
        extra={"request_id": _request_id(request)},
    )
    return _error_response(
        request=request,
        status_code=422,
        code="validation_error",
        message="Request validation failed.",
        details=details,
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    code = _CODE_BY_STATUS.get(exc.status_code, f"http_{exc.status_code}")
    message = exc.detail if isinstance(exc.detail, str) else "HTTP error."
    if exc.status_code >= 500:
        logger.error(
            "%s %s -> %s (%s): %s",
            request.method,
            request.url.path,
            exc.status_code,
            code,
            message,
            extra={"request_id": _request_id(request)},
        )
    return _error_response(
        request=request,
        status_code=exc.status_code,
        code=code,
        message=message,
        headers=getattr(exc, "headers", None),
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    logger.exception(
        "Unhandled exception on %s %s",
        request.method,
        request.url.path,
        extra={"request_id": _request_id(request)},
    )
    return _error_response(
        request=request,
        status_code=500,
        code="internal_error",
        message="Internal server error.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
