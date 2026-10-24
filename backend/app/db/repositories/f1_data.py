"""Idempotent persistence of structured F1 data (calendar, sessions, results, standings).

Every write is ``INSERT ... ON CONFLICT (natural key) DO UPDATE ... WHERE <data differs>``:
* re-ingesting identical data writes nothing (rows are reported as ``unchanged``),
* changed data updates the row in place (``updated``), unseen data is inserted (``new``).

``fetched_at``/``source_id`` therefore mean "when this row was last written from that source";
overall freshness of a source is ``sources.last_success_at``.

Reference entities (seasons, circuits, drivers, constructors) are upserted as dependencies and
are not counted. Counted records: races, sessions, results and both standings tables.
"""

from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import RaceStatus
from app.db.models import (
    Circuit,
    Constructor,
    ConstructorStanding,
    Driver,
    DriverStanding,
    Race,
    RaceResult,
    RaceSession,
    Season,
)
from app.sources.base import (
    ConstructorRecord,
    DriverRecord,
    StructuredSnapshot,
)

BATCH_SIZE = 200


@dataclass
class UpsertCounts:
    new: int = 0
    updated: int = 0
    unchanged: int = 0

    def add(self, other: "UpsertCounts") -> None:
        self.new += other.new
        self.updated += other.updated
        self.unchanged += other.unchanged

    @property
    def total(self) -> int:
        return self.new + self.updated + self.unchanged


def _chunks(rows: Sequence[dict[str, Any]]) -> Iterable[Sequence[dict[str, Any]]]:
    for start in range(0, len(rows), BATCH_SIZE):
        yield rows[start : start + BATCH_SIZE]


def _dedupe(rows: Iterable[dict[str, Any]], key_cols: Sequence[str]) -> list[dict[str, Any]]:
    """Last row wins per natural key (a single statement may not touch a row twice)."""
    unique: dict[Hashable, dict[str, Any]] = {}
    for row in rows:
        unique[tuple(row[c] for c in key_cols)] = row
    return list(unique.values())


async def _upsert(
    session: AsyncSession,
    model: type,
    rows: Sequence[dict[str, Any]],
    *,
    conflict: Sequence[str],
    compare: Sequence[str],
    also_set: Sequence[str] = (),
) -> UpsertCounts:
    """Upsert ``rows``; update only when one of the ``compare`` columns differs."""
    counts = UpsertCounts()
    rows = _dedupe(rows, conflict)
    if not rows:
        return counts
    table = model.__table__  # type: ignore[attr-defined]
    for chunk in _chunks(rows):
        stmt = pg_insert(model).values(list(chunk))
        set_: dict[str, Any] = {c: stmt.excluded[c] for c in (*compare, *also_set)}
        if "updated_at" in table.c:
            set_["updated_at"] = func.now()
        differs = or_(*[table.c[c].is_distinct_from(stmt.excluded[c]) for c in compare])
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c[c] for c in conflict], set_=set_, where=differs
        ).returning(literal_column("(xmax = 0)"))
        flags = (await session.scalars(stmt)).all()  # only inserted/updated rows come back
        inserted = sum(1 for f in flags if f)
        counts.new += inserted
        counts.updated += len(flags) - inserted
        counts.unchanged += len(chunk) - len(flags)
    return counts


async def _ids_by_external_id(session: AsyncSession, model: type, external_ids: Iterable[str]) -> dict[str, UUID]:
    ids = list(set(external_ids))
    if not ids:
        return {}
    rows = await session.execute(
        select(model.external_id, model.id).where(model.external_id.in_(ids))  # type: ignore[attr-defined]
    )
    return {external_id: row_id for external_id, row_id in rows.all()}


async def _ensure_seasons(session: AsyncSession, years: Iterable[int]) -> dict[int, UUID]:
    wanted = sorted(set(years))
    if not wanted:
        return {}
    await session.execute(
        pg_insert(Season).values([{"year": y} for y in wanted]).on_conflict_do_nothing(index_elements=["year"])
    )
    rows = await session.execute(select(Season.year, Season.id).where(Season.year.in_(wanted)))
    return {year: season_id for year, season_id in rows.all()}


async def _upsert_references(
    session: AsyncSession,
    snapshot: StructuredSnapshot,
) -> tuple[dict[str, UUID], dict[str, UUID], dict[str, UUID]]:
    """Upsert circuits, drivers and constructors; return external_id -> id maps."""
    circuits = {r.circuit.external_id: r.circuit for r in snapshot.races if r.circuit}
    drivers: dict[str, DriverRecord] = {}
    constructors: dict[str, ConstructorRecord] = {}
    for res in snapshot.results:
        drivers[res.driver.external_id] = res.driver
        constructors[res.constructor.external_id] = res.constructor
    for ds in snapshot.driver_standings:
        drivers[ds.driver.external_id] = ds.driver
    for cs in snapshot.constructor_standings:
        constructors[cs.constructor.external_id] = cs.constructor

    await _upsert(
        session, Circuit,
        [
            {"external_id": c.external_id, "name": c.name, "locality": c.locality, "country": c.country,
             "latitude": c.latitude, "longitude": c.longitude}
            for c in circuits.values()
        ],
        conflict=["external_id"], compare=["name", "locality", "country", "latitude", "longitude"],
    )
    await _upsert(
        session, Driver,
        [
            {"external_id": d.external_id, "code": d.code, "given_name": d.given_name,
             "family_name": d.family_name, "nationality": d.nationality, "url": d.url}
            for d in drivers.values()
        ],
        conflict=["external_id"], compare=["code", "given_name", "family_name", "nationality", "url"],
    )
    await _upsert(
        session, Constructor,
        [
            {"external_id": c.external_id, "name": c.name, "nationality": c.nationality, "url": c.url}
            for c in constructors.values()
        ],
        conflict=["external_id"], compare=["name", "nationality", "url"],
    )
    return (
        await _ids_by_external_id(session, Circuit, circuits),
        await _ids_by_external_id(session, Driver, drivers),
        await _ids_by_external_id(session, Constructor, constructors),
    )


async def persist_snapshot(
    session: AsyncSession, snapshot: StructuredSnapshot, *, source_id: UUID, fetched_at: datetime
) -> UpsertCounts:
    """Write a snapshot. The caller owns the transaction (all-or-nothing)."""
    total = UpsertCounts()
    if snapshot.record_count == 0:
        return total

    prov = {"source_id": source_id, "fetched_at": fetched_at}
    season_ids = await _ensure_seasons(
        session,
        {r.season for r in snapshot.races}
        | {r.season for r in snapshot.results}
        | {s.season for s in snapshot.driver_standings}
        | {s.season for s in snapshot.constructor_standings},
    )
    circuit_ids, driver_ids, constructor_ids = await _upsert_references(session, snapshot)

    # Races. `status` is only written when the results component was read completely, so a
    # failed results fetch can never flip a completed race back to "scheduled".
    rounds_with_results = {(r.season, r.round_number) for r in snapshot.results}
    race_rows = []
    for race in snapshot.races:
        row = {
            "season_id": season_ids[race.season],
            "round_number": race.round_number,
            "external_id": race.external_id,
            "name": race.name,
            "race_date": race.race_date,
            "circuit_id": circuit_ids.get(race.circuit.external_id) if race.circuit else None,
            **prov,
        }
        if snapshot.results_complete:
            known = (race.season, race.round_number) in rounds_with_results
            row["status"] = RaceStatus.COMPLETED.value if known else RaceStatus.SCHEDULED.value
        race_rows.append(row)
    compare = ["external_id", "name", "race_date", "circuit_id"]
    if snapshot.results_complete:
        compare.append("status")
    total.add(
        await _upsert(
            session, Race, race_rows,
            conflict=["season_id", "round_number"], compare=compare, also_set=["source_id", "fetched_at"],
        )
    )

    race_ids = await _race_ids(session, season_ids)

    session_rows = [
        {"race_id": race_ids[(race.season, race.round_number)], "session_type": s.session_type.value,
         "starts_at": s.starts_at, **prov}
        for race in snapshot.races
        for s in race.sessions
    ]
    total.add(
        await _upsert(
            session, RaceSession, session_rows,
            conflict=["race_id", "session_type"], compare=["starts_at"], also_set=["source_id", "fetched_at"],
        )
    )

    result_rows = [
        {"race_id": race_ids[(r.season, r.round_number)], "driver_id": driver_ids[r.driver.external_id],
         "constructor_id": constructor_ids[r.constructor.external_id], "position": r.position,
         "points": r.points, "status": r.status, "grid_position": r.grid_position, "laps": r.laps, **prov}
        for r in snapshot.results
    ]
    total.add(
        await _upsert(
            session, RaceResult, result_rows,
            conflict=["race_id", "driver_id"],
            compare=["constructor_id", "position", "points", "status", "grid_position", "laps"],
            also_set=["source_id", "fetched_at"],
        )
    )

    driver_standing_rows = [
        {"race_id": race_ids[(s.season, s.round_number)], "driver_id": driver_ids[s.driver.external_id],
         "position": s.position, "points": s.points, "wins": s.wins, **prov}
        for s in snapshot.driver_standings
    ]
    total.add(
        await _upsert(
            session, DriverStanding, driver_standing_rows,
            conflict=["race_id", "driver_id"], compare=["position", "points", "wins"],
            also_set=["source_id", "fetched_at"],
        )
    )

    constructor_standing_rows = [
        {"race_id": race_ids[(s.season, s.round_number)],
         "constructor_id": constructor_ids[s.constructor.external_id],
         "position": s.position, "points": s.points, "wins": s.wins, **prov}
        for s in snapshot.constructor_standings
    ]
    total.add(
        await _upsert(
            session, ConstructorStanding, constructor_standing_rows,
            conflict=["race_id", "constructor_id"], compare=["position", "points", "wins"],
            also_set=["source_id", "fetched_at"],
        )
    )
    return total


async def _race_ids(session: AsyncSession, season_ids: dict[int, UUID]) -> dict[tuple[int, int], UUID]:
    rows = await session.execute(
        select(Season.year, Race.round_number, Race.id)
        .join(Season, Season.id == Race.season_id)
        .where(Race.season_id.in_(list(season_ids.values())))
    )
    return {(year, round_number): race_id for year, round_number, race_id in rows.all()}
