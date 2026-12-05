from datetime import UTC, datetime

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession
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
async def readyz(db: DbSession, response: Response) -> ReadinessResponse:
    db_status = "ok"
    overall = "ready"
    try:
        await db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db_status = "unavailable"
        overall = "degraded"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    settings = get_settings()
    return ReadinessResponse(
        status=overall,
        checks={
            "api": "ok",
            "database": db_status,
            "storage": settings.storage_provider,
            "ingestion": settings.ingestion_mode,
        },
        timestamp=datetime.now(UTC),
    )
