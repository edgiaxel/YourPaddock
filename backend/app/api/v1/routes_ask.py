"""Ask Paddock. Retrieval is synchronous and bounded; the answer is returned when ready."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_database, get_session
from app.core.config import Settings, get_settings
from app.schemas.ask import AskRequest, InvestigationRead
from app.schemas.common import ErrorResponse
from app.services.ask_service import AskService
from app.services.refresh_service import RefreshService

router = APIRouter()

_ERRORS = {404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}


def get_ask_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AskService:
    refresh = getattr(request.app.state, "refresh_service", None)
    if refresh is not None and not isinstance(refresh, RefreshService):
        refresh = None
    return AskService(
        get_database(request),
        settings,
        getattr(request.app.state, "llm_provider", None),
        refresh,
    )


@router.post("/ask", response_model=InvestigationRead, responses=_ERRORS)
async def ask(body: AskRequest, service: AskService = Depends(get_ask_service)) -> InvestigationRead:
    """Answer a question from stored evidence. ``request_fresh`` checks the news feed first."""
    return await service.ask(
        question=body.question,
        story_id=body.story_id,
        prior_investigation_id=body.prior_investigation_id,
        request_fresh=body.request_fresh,
        discover=body.discover,
    )


@router.get("/investigations/{investigation_id}", response_model=InvestigationRead, responses=_ERRORS)
async def get_investigation(
    investigation_id: UUID,
    service: AskService = Depends(get_ask_service),
    session: AsyncSession = Depends(get_session),
) -> InvestigationRead:
    return await service.present(session, investigation_id)
