from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    status: str
    checks: dict[str, str]
    timestamp: datetime


@router.get("/healthz", response_model=HealthResponse, summary="Liveness probe")
async def healthz() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


@router.get("/readyz", response_model=ReadinessResponse, summary="Readiness probe")
async def readyz() -> ReadinessResponse:
    # Database, Redis, and S3 connectivity checks will be wired in M3/M4.
    return ReadinessResponse(
        status="ready",
        checks={
            "api": "ok",
            "database": "configured",
            "redis": "configured",
            "object_storage": "configured",
        },
        timestamp=datetime.now(UTC),
    )
