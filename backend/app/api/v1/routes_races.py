from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.models import Race, Source
from app.db.repositories import f1_data
from app.schemas.f1 import (
    CalendarResponse,
    CircuitOut,
    ConstructorOut,
    DriverOut,
    RaceDetailOut,
    RaceResultOut,
    RaceSummaryOut,
    SessionOut,
)

router = APIRouter(prefix="/races")


def _resolve_season(season_param: int | None, available: list[int], settings: Settings) -> int:
    if season_param is not None:
        return season_param
    if available:
        return available[0]
    # Fallback to configured season or current calendar year
    try:
        return int(settings.jolpica_season)
    except ValueError:
        return datetime.now(UTC).year


def _build_summary(race: Race) -> RaceSummaryOut:
    return RaceSummaryOut(
        id=race.id,
        season=race.season.year,
        round_number=race.round_number,
        name=race.name,
        race_date=race.race_date,
        official_url=race.official_url,
        status=race.status,
        circuit=CircuitOut.model_validate(race.circuit) if race.circuit else None,
        sessions=[
            SessionOut(
                id=s.id,
                session_type=s.session_type,
                starts_at=s.starts_at,
                status=s.status,
            )
            for s in race.sessions
        ],
        has_results=len(race.results) > 0,
        source_id=race.source_id,
        fetched_at=race.fetched_at,
    )


@router.get("", response_model=CalendarResponse)
async def list_races(
    season: int | None = Query(None, description="Season year (e.g. 2026)"),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> CalendarResponse:
    """Grand Prix calendar for a season in chronological order."""
    available = await f1_data.get_available_seasons(session)
    selected_season = _resolve_season(season, available, settings)

    races = await f1_data.get_races(session, selected_season)
    next_race = await f1_data.get_next_race(session, selected_season)
    last_updated_at = await f1_data.get_latest_f1_update(session, selected_season)

    races_out = [_build_summary(r) for r in races]

    return CalendarResponse(
        season=selected_season,
        available_seasons=available if available else [selected_season],
        races=races_out,
        next_race_id=next_race.id if next_race else None,
        last_updated_at=last_updated_at,
        source_attribution="Data via Jolpica-F1 (CC BY-NC-SA 4.0)",
    )


@router.get("/{race_id}", response_model=RaceDetailOut)
async def get_race_detail(
    race_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> RaceDetailOut:
    """Selected Grand Prix event schedule, circuit info, and classification results."""
    race = await f1_data.get_race_by_id(session, race_id)
    if race is None:
        raise AppError(status_code=404, code="race_not_found", message="Race not found.")

    source_name = None
    source_url = None
    if race.source_id:
        source = await session.get(Source, race.source_id)
        if source:
            source_name = source.name
            source_url = source.base_url

    results_out = [
        RaceResultOut(
            id=r.id,
            position=r.position,
            points=r.points,
            status=r.status,
            grid_position=r.grid_position,
            laps=r.laps,
            driver=DriverOut.model_validate(r.driver),
            constructor=ConstructorOut.model_validate(r.constructor),
            source_id=r.source_id,
            fetched_at=r.fetched_at,
        )
        for r in race.results
    ]

    summary = _build_summary(race)

    return RaceDetailOut(
        **summary.model_dump(),
        results=results_out,
        source_name=source_name,
        source_url=source_url,
    )


@router.get("/{race_id}/results", response_model=list[RaceResultOut])
async def get_race_results(
    race_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[RaceResultOut]:
    """Race classification results for the specified Grand Prix."""
    race = await f1_data.get_race_by_id(session, race_id)
    if race is None:
        raise AppError(status_code=404, code="race_not_found", message="Race not found.")

    results = await f1_data.get_race_results(session, race_id)
    return [
        RaceResultOut(
            id=r.id,
            position=r.position,
            points=r.points,
            status=r.status,
            grid_position=r.grid_position,
            laps=r.laps,
            driver=DriverOut.model_validate(r.driver),
            constructor=ConstructorOut.model_validate(r.constructor),
            source_id=r.source_id,
            fetched_at=r.fetched_at,
        )
        for r in results
    ]
