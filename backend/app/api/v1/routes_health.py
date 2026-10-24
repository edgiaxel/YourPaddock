from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.api.deps import get_database_optional
from app.db.session import Database, DatabaseStatus, check_database
from app.schemas.health import DatabaseHealthResponse

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    timestamp: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness only. Deliberately does not touch the database."""
    return HealthResponse(
        status="ok",
        app="Your Paddock",
        version="0.1.0",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    responses={503: {"model": DatabaseHealthResponse}},
)
async def database_health(
    response: Response, database: Database | None = Depends(get_database_optional)
) -> DatabaseHealthResponse:
    """Readiness for the database: 200 when reachable, 503 otherwise.

    Kept separate from liveness so uptime pings do not keep a scale-to-zero Neon
    compute awake. Reports status and latency only, never connection details.
    """
    result = await check_database(database)
    if result.status != DatabaseStatus.OK:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return DatabaseHealthResponse(status=result.status, latency_ms=result.latency_ms)
