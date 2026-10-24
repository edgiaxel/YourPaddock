from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.config import Settings, get_settings
from app.db.models import RefreshRun, Source
from app.db.repositories import f1_data
from app.db.repositories.news import NewsQuery, StoryQuery
from app.schemas.f1 import (
    CircuitOut,
    ConstructorOut,
    ConstructorStandingOut,
    DriverOut,
    DriverStandingOut,
    OverviewResponse,
    RaceSummaryOut,
    SessionOut,
)
from app.services import news_service

router = APIRouter(prefix="/overview")


@router.get("", response_model=OverviewResponse)
async def get_overview(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> OverviewResponse:
    """Consolidated overview: next race, championship snapshot, and refresh freshness."""
    available = await f1_data.get_available_seasons(session)
    if available:
        selected_season = available[0]
    else:
        try:
            selected_season = int(settings.jolpica_season)
        except ValueError:
            selected_season = datetime.now(UTC).year

    # 1. Next or current race
    next_race_model = await f1_data.get_next_race(session, selected_season)
    next_race_out = None
    if next_race_model:
        next_race_out = RaceSummaryOut(
            id=next_race_model.id,
            season=next_race_model.season.year,
            round_number=next_race_model.round_number,
            name=next_race_model.name,
            race_date=next_race_model.race_date,
            official_url=next_race_model.official_url,
            status=next_race_model.status,
            circuit=CircuitOut.model_validate(next_race_model.circuit) if next_race_model.circuit else None,
            sessions=[
                SessionOut(
                    id=s.id,
                    session_type=s.session_type,
                    starts_at=s.starts_at,
                    status=s.status,
                )
                for s in next_race_model.sessions
            ],
            has_results=len(next_race_model.results) > 0,
            source_id=next_race_model.source_id,
            fetched_at=next_race_model.fetched_at,
        )

    # 2. Driver standings snapshot (top 3)
    _, _, driver_items = await f1_data.get_latest_driver_standings(session, selected_season)
    top_drivers = [
        DriverStandingOut(
            id=s.id,
            position=s.position,
            points=s.points,
            wins=s.wins,
            driver=DriverOut.model_validate(s.driver),
            constructor=ConstructorOut.model_validate(c) if c else None,
            race_id=s.race_id,
            round_number=s.race.round_number,
            season=s.race.season.year,
            fetched_at=s.fetched_at,
        )
        for s, c in driver_items[:5]
    ]

    # 3. Constructor standings snapshot (top 3)
    _, _, constructor_items = await f1_data.get_latest_constructor_standings(session, selected_season)
    top_constructors = [
        ConstructorStandingOut(
            id=s.id,
            position=s.position,
            points=s.points,
            wins=s.wins,
            constructor=ConstructorOut.model_validate(s.constructor),
            race_id=s.race_id,
            round_number=s.race.round_number,
            season=s.race.season.year,
            fetched_at=s.fetched_at,
        )
        for s in constructor_items[:5]
    ]

    # 4. Refresh status and sources
    last_refresh_at = await session.scalar(select(func.max(RefreshRun.finished_at)))
    active_sources = await session.scalar(
        select(func.count(Source.id)).where(Source.enabled.is_(True))
    )

    timeline = await news_service.list_stories(session, StoryQuery(page=1, page_size=8))
    top_news = await news_service.list_news(
        session, settings, NewsQuery(one_per_story=True, min_importance=3, page=1, page_size=5)
    )
    changes = await news_service.changes(session, settings)
    latest_refresh = await news_service.latest_refresh_brief(session)

    return OverviewResponse(
        season=selected_season,
        next_race=next_race_out,
        top_drivers=top_drivers,
        top_constructors=top_constructors,
        last_refresh_at=last_refresh_at,
        active_sources_count=active_sources or 0,
        timeline=timeline.items,
        top_news=top_news.items,
        changes=changes,
        latest_refresh=latest_refresh,
        news_sources=top_news.sources,
    )
