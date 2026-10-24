import secrets
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.config import settings
from app.core.errors import AppError, DatabaseNotConfiguredError
from app.db.enums import RefreshTrigger
from app.db.repositories import refresh_runs as refresh_repo
from app.db.repositories import sources as sources_repo
from app.schemas.common import ErrorResponse
from app.schemas.refresh import RefreshAccepted, RefreshRunRead
from app.services.refresh_service import (
    RefreshAlreadyRunningError,
    RefreshService,
    RefreshTooSoonError,
)

router = APIRouter()

_ERRORS = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


def get_refresh_service(request: Request) -> RefreshService:
    service = getattr(request.app.state, "refresh_service", None)
    if service is None:
        raise DatabaseNotConfiguredError
    return service


def require_admin(authorization: str | None = Header(default=None)) -> None:
    """Guard for the targeted per-source refresh.

    If REFRESH_ADMIN_TOKEN is set it must be supplied as a Bearer token. If it is not set the
    endpoint is only available outside production (local development / tests).
    """
    token = settings.refresh_admin_token
    if token is None:
        if settings.app_env == "production":
            raise AppError(403, "admin_token_required", "This endpoint is disabled: no admin token is configured.")
        return
    supplied = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else ""
    if not secrets.compare_digest(supplied.encode(), token.get_secret_value().encode()):
        raise AppError(401, "unauthorized", "A valid admin token is required.", headers={"WWW-Authenticate": "Bearer"})


async def _start(
    service: RefreshService, background: BackgroundTasks, slugs: list[str] | None
) -> RefreshAccepted:
    try:
        run_id = await service.start(RefreshTrigger.MANUAL, enforce_cooldown=True)
    except RefreshAlreadyRunningError as exc:
        raise AppError(
            409, "refresh_in_progress", "A refresh is already running.",
            details={"run_id": str(exc.run_id)} if exc.run_id else None,
        ) from None
    except RefreshTooSoonError as exc:
        raise AppError(
            429, "refresh_too_soon", f"A refresh ran moments ago. Try again in {exc.retry_after_seconds}s.",
            details={"run_id": str(exc.last_run_id)},
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from None
    # The pipeline runs after the response is sent; poll GET /refresh/{run_id} for progress.
    background.add_task(service.execute, run_id, source_slugs=slugs)
    return RefreshAccepted(run_id=run_id, status="running")


@router.post(
    "/refresh", response_model=RefreshAccepted, status_code=status.HTTP_202_ACCEPTED, responses=_ERRORS
)
async def start_refresh(
    background: BackgroundTasks, service: RefreshService = Depends(get_refresh_service)
) -> RefreshAccepted:
    """Start a refresh of every enabled source and return its ``run_id`` immediately."""
    return await _start(service, background, None)


@router.post(
    "/sources/{source_id}/refresh",
    response_model=RefreshAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    responses=_ERRORS | {401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    dependencies=[Depends(require_admin)],
)
async def start_source_refresh(
    source_id: UUID,
    background: BackgroundTasks,
    service: RefreshService = Depends(get_refresh_service),
    session: AsyncSession = Depends(get_session),
) -> RefreshAccepted:
    """Targeted refresh of one source (development/admin use)."""
    source = await sources_repo.get_source_by_id(session, source_id)
    if source is None or source.slug not in service.known_slugs:
        raise AppError(404, "source_not_found", "No such source.")
    return await _start(service, background, [source.slug])


@router.get("/refresh/latest", response_model=RefreshRunRead, responses=_ERRORS)
async def latest_refresh(session: AsyncSession = Depends(get_session)) -> RefreshRunRead:
    """The most recent refresh run with per-source outcomes. 404 means none has run yet."""
    run = await refresh_repo.get_latest_run_with_sources(session)
    if run is None:
        raise AppError(404, "no_refresh_yet", "No refresh has run yet.")
    return RefreshRunRead.from_run(run)


@router.get("/refresh/{run_id}", response_model=RefreshRunRead, responses=_ERRORS)
async def get_refresh(run_id: UUID, session: AsyncSession = Depends(get_session)) -> RefreshRunRead:
    """Status and per-source results of one run (poll this after POST /refresh)."""
    run = await refresh_repo.get_run_with_sources(session, run_id)
    if run is None:
        raise AppError(404, "run_not_found", "No such refresh run.")
    return RefreshRunRead.from_run(run)
