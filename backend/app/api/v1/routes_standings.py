from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.config import Settings, get_settings
from app.db.models import Source
from app.db.repositories import f1_data
from app.schemas.f1 import (
    ConstructorOut,
    ConstructorStandingOut,
    ConstructorStandingsResponse,
    DriverOut,
    DriverStandingOut,
    DriverStandingsResponse,
)

router = APIRouter(prefix="/standings")


def _resolve_season(season_param: int | None, available: list[int], settings: Settings) -> int:
    if season_param is not None:
        return season_param
    if available:
        return available[0]
    try:
        return int(settings.jolpica_season)
    except ValueError:
        return datetime.now(UTC).year


@router.get("/drivers", response_model=DriverStandingsResponse)
async def get_driver_standings(
    season: int | None = Query(None, description="Season year (e.g. 2026)"),
    round: int | None = Query(None, alias="round", description="Specific round number"),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> DriverStandingsResponse:
    """Drivers' championship standings, optionally filtered by season and round."""
    available = await f1_data.get_available_seasons(session)
    selected_season = _resolve_season(season, available, settings)

    found_round, race_name, items = await f1_data.get_latest_driver_standings(
        session, selected_season, round_number=round
    )
    last_updated_at = await f1_data.get_latest_f1_update(session, selected_season)

    # Resolve source name if available
    source_name = None
    if items and items[0][0].source_id:
        src = await session.get(Source, items[0][0].source_id)
        if src:
            source_name = src.name

    standings_out = [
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
            source_name=source_name,
            fetched_at=s.fetched_at,
        )
        for s, c in items
    ]

    return DriverStandingsResponse(
        season=selected_season,
        available_seasons=available if available else [selected_season],
        round_number=found_round,
        round_name=race_name,
        items=standings_out,
        last_updated_at=last_updated_at,
        source_attribution="Data via Jolpica-F1 (CC BY-NC-SA 4.0)",
    )


@router.get("/constructors", response_model=ConstructorStandingsResponse)
async def get_constructor_standings(
    season: int | None = Query(None, description="Season year (e.g. 2026)"),
    round: int | None = Query(None, alias="round", description="Specific round number"),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> ConstructorStandingsResponse:
    """Constructors' championship standings, optionally filtered by season and round."""
    available = await f1_data.get_available_seasons(session)
    selected_season = _resolve_season(season, available, settings)

    found_round, race_name, items = await f1_data.get_latest_constructor_standings(
        session, selected_season, round_number=round
    )
    last_updated_at = await f1_data.get_latest_f1_update(session, selected_season)

    source_name = None
    if items and items[0].source_id:
        src = await session.get(Source, items[0].source_id)
        if src:
            source_name = src.name

    standings_out = [
        ConstructorStandingOut(
            id=s.id,
            position=s.position,
            points=s.points,
            wins=s.wins,
            constructor=ConstructorOut.model_validate(s.constructor),
            race_id=s.race_id,
            round_number=s.race.round_number,
            season=s.race.season.year,
            source_name=source_name,
            fetched_at=s.fetched_at,
        )
        for s in items
    ]

    return ConstructorStandingsResponse(
        season=selected_season,
        available_seasons=available if available else [selected_season],
        round_number=found_round,
        round_name=race_name,
        items=standings_out,
        last_updated_at=last_updated_at,
        source_attribution="Data via Jolpica-F1 (CC BY-NC-SA 4.0)",
    )
