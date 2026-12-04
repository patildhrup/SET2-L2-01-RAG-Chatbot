"""Shared response schemas: errors and health probes."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class APIModel(BaseModel):
    """Base for API-facing models; allows building from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(APIModel):
    code: str
    message: str
    details: Any | None = None
    request_id: str


class ErrorResponse(APIModel):
    error: ErrorDetail


class ComponentCheck(APIModel):
    name: str
    status: Literal["ok", "error"]
    detail: str | None = None


class HealthResponse(APIModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str


class ReadinessResponse(APIModel):
    status: Literal["ready", "degraded"]
    service: str
    version: str
    environment: str
    checks: list[ComponentCheck]
