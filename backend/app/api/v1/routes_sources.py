from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.db.repositories import sources as sources_repo
from app.schemas.common import ErrorResponse
from app.schemas.sources import SourceRead

router = APIRouter()


@router.get(
    "/sources",
    response_model=list[SourceRead],
    responses={503: {"model": ErrorResponse}},
)
async def list_sources(session: AsyncSession = Depends(get_session)) -> list[SourceRead]:
    """Public source status and metadata. Never includes credentials."""
    rows = await sources_repo.list_sources(session)
    return [SourceRead.model_validate(row) for row in rows]
