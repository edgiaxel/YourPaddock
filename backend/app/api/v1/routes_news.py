"""News feed, development timeline and story detail.

Story detail may fetch the original article page once, then keeps the extracted text.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_database, get_session
from app.db.session import Database
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.enums import ReportLabel, StoryCategory, StoryStatus
from app.db.repositories.news import NewsQuery, StoryQuery
from app.schemas.common import ErrorResponse
from app.schemas.news import ChangesResponse, NewsFacets, NewsListResponse, StoryDetail, StoryListResponse
from app.services import news_service

router = APIRouter()

_NOT_FOUND = {404: {"model": ErrorResponse}}


def _news_query(
    q: str | None = Query(None, max_length=200),
    label: ReportLabel | None = None,
    category: StoryCategory | None = None,
    source: str | None = Query(None, max_length=80, description="Source slug."),
    driver: str | None = Query(None, max_length=80, description="Driver external id."),
    constructor: str | None = Query(None, max_length=80, description="Constructor external id."),
    race: str | None = Query(None, max_length=80, description="Race id (UUID as text)."),
    regulation: str | None = Query(None, max_length=80),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    since: datetime | None = Query(None, description="Items published or changed at/after this instant."),
    min_importance: int | None = Query(None, ge=1, le=5),
    one_per_story: bool = Query(False, description="Keep only the latest item of each development."),
    story_id: UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
) -> NewsQuery:
    return NewsQuery(
        q=q,
        label=label.value if label else None,
        category=category.value if category else None,
        source_slug=source,
        driver=driver,
        constructor=constructor,
        race=race,
        regulation=regulation,
        date_from=date_from,
        date_to=date_to,
        since=since,
        min_importance=min_importance,
        one_per_story=one_per_story,
        story_id=story_id,
        page=page,
        page_size=page_size,
    )


@router.get("/news", response_model=NewsListResponse)
async def list_news(
    query: NewsQuery = Depends(_news_query),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> NewsListResponse:
    """Chronological news items with filters, source freshness and the latest refresh brief."""
    return await news_service.list_news(session, settings, query)


@router.get("/news/facets", response_model=NewsFacets)
async def news_facets(
    query: NewsQuery = Depends(_news_query),
    session: AsyncSession = Depends(get_session),
) -> NewsFacets:
    """Filter counts for the current news query (each facet ignores its own selected value)."""
    return await news_service.news_facets(session, query)


@router.get("/news/changes", response_model=ChangesResponse)
async def news_changes(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> ChangesResponse:
    """What changed since the previous successful refresh (first import: every news item)."""
    return await news_service.changes(session, settings)


@router.get("/stories", response_model=StoryListResponse)
async def list_stories(
    q: str | None = Query(None, max_length=200),
    category: StoryCategory | None = None,
    status: StoryStatus | None = None,
    driver: str | None = Query(None, max_length=80),
    constructor: str | None = Query(None, max_length=80),
    race: str | None = Query(None, max_length=80),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> StoryListResponse:
    """Developments grouped from source items, newest first."""
    return await news_service.list_stories(
        session,
        StoryQuery(
            q=q,
            category=category.value if category else None,
            status=status.value if status else None,
            driver=driver,
            constructor=constructor,
            race=race,
            page=page,
            page_size=page_size,
        ),
    )


@router.get("/stories/{story_id}", response_model=StoryDetail, responses=_NOT_FOUND)
async def get_story(
    story_id: UUID,
    session: AsyncSession = Depends(get_session),
    database: Database = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> StoryDetail:
    """One development: chronological items, claims, related entities and a path into Ask Paddock."""
    detail = await news_service.get_story(session, story_id, database=database, settings=settings)
    if detail is None:
        raise AppError(404, "story_not_found", "Story not found.")
    return detail
