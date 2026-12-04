"""Liveness and readiness probes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.api.deps import DbSession, SettingsDep, VectorStoreDep
from app.schemas.common import ComponentCheck, HealthResponse, ReadinessResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness probe",
)
async def liveness(settings: SettingsDep) -> HealthResponse:
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
    summary="Readiness probe",
)
def readiness(
    response: Response,
    settings: SettingsDep,
    session: DbSession,
    vector_store: VectorStoreDep,
) -> ReadinessResponse:
    checks: list[ComponentCheck] = []

    try:
        session.execute(text("SELECT 1"))
        checks.append(ComponentCheck(name="database", status="ok"))
    except Exception as exc:
        logger.warning("Database readiness check failed: %s", exc)
        checks.append(
            ComponentCheck(
                name="database", status="error", detail=type(exc).__name__
            )
        )

    try:
        vector_store.heartbeat()
        checks.append(ComponentCheck(name="vector_store", status="ok"))
    except Exception as exc:
        logger.warning("Vector store readiness check failed: %s", exc)
        checks.append(
            ComponentCheck(
                name="vector_store", status="error", detail=type(exc).__name__
            )
        )

    ready = all(check.status == "ok" for check in checks)
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if ready else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        checks=checks,
    )
