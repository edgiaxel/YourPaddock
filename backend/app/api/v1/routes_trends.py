"""Read-only trend series. Numbers come from stored results, not a model."""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_session
from app.db.models import Constructor, Driver, Race, RaceResult, Season
from app.db.repositories import f1_data
from app.schemas.common import ReadModel, UTCDatetime
from app.services.trends import (
    RoundRef,
    TrendResult,
    completed_rounds,
    finish_trend,
    missing_rounds,
    points_by_round,
    points_window,
)

router = APIRouter(prefix="/trends")


class TrendsResponse(ReadModel):
    season: int
    available_seasons: list[int]
    window: int
    attribution: str
    last_updated_at: UTCDatetime | None
    note: str
    qualifying_vs_finish: None = None
    qualifying_reason: str
    gaps: list[dict]
    driver_points_by_round: list[dict]
    constructor_points_by_round: list[dict]
    recent_points: dict
    finish_trend: list[dict]


@router.get("", response_model=TrendsResponse)
async def get_trends(
    season: int | None = None,
    window: int = Query(default=5, ge=3, le=5),
    session: AsyncSession = Depends(get_session),
) -> TrendsResponse:
    if window not in (3, 5):
        window = 5
    available = await f1_data.get_available_seasons(session)
    selected = season if season in available else (available[0] if available else 0)
    rows = (
        await session.execute(
            select(RaceResult, Race, Driver, Constructor)
            .join(Race, Race.id == RaceResult.race_id)
            .join(Season, Season.id == Race.season_id)
            .join(Driver, Driver.id == RaceResult.driver_id)
            .join(Constructor, Constructor.id == RaceResult.constructor_id)
            .where(Season.year == selected)
        )
    ).all()
    races = (
        await session.scalars(
            select(Race).join(Season, Season.id == Race.season_id).where(Season.year == selected)
        )
    ).all()
    results = [
        TrendResult(
            season=selected,
            round_number=race.round_number,
            race_name=race.name,
            driver_key=driver.code or driver.external_id,
            driver_name=f"{driver.given_name} {driver.family_name}",
            constructor_key=constructor.external_id,
            constructor_name=constructor.name,
            position=result.position,
            points=result.points if isinstance(result.points, Decimal) else Decimal(str(result.points)),
            status=result.status,
        )
        for result, race, driver, constructor in rows
    ]
    round_refs = [
        RoundRef(selected, race.round_number, race.name, False)
        for race in races
    ]
    fetched = [result.fetched_at for result, *_rest in rows if result.fetched_at]
    by_round = points_by_round(results)
    return TrendsResponse(
        season=selected,
        available_seasons=available,
        window=window,
        attribution="Grand Prix results via Jolpica-F1 (CC BY-NC-SA 4.0). Sprint results are not stored.",
        last_updated_at=max(fetched) if fetched else None,
        note=(
            "Points are the sum of grand prix race results in round order. "
            "They are not the official championship, because sprint points are not in this database. "
            "Finishing position is not pace."
        ),
        qualifying_reason=(
            "Qualifying classification is not stored. The race result has a starting grid, "
            "which is not the same as qualifying order, so that comparison is not charted."
        ),
        gaps=[
            {"round_number": gap.round_number, "race_name": gap.race_name, "reason": "No stored result rows."}
            for gap in missing_rounds(round_refs, results)
        ],
        driver_points_by_round=by_round["drivers"][:8],
        constructor_points_by_round=by_round["constructors"][:8],
        recent_points=points_window(results, last=window) if results else {"last": window, "rounds": [], "drivers": []},
        finish_trend=finish_trend(results),
    )
