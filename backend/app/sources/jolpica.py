"""Jolpica-F1 (Ergast-compatible) adapter: calendar, race results, championship standings.

Terms (verified 2026-10-24): free for non-commercial use under CC BY-NC-SA 4.0; commercial use
needs the maintainers' permission. Unauthenticated limits: 4 requests/second burst and 500
requests/hour sustained, so this adapter makes at most a handful of requests per run, spaced out
by the client's rate limiter.

Components and failure semantics:
* schedule  - required. If it cannot be read the whole fetch fails (nothing can be linked).
* results / driver standings / constructor standings - optional. A failure is reported as a
  ComponentFailure (partial failure) and that component is simply absent from the snapshot.
  Results are atomic: if pagination cannot complete, none of the fetched result rows are used,
  because a race with half its classification would be misleading.
"""

import logging
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from app.db.enums import SessionType
from app.sources.base import (
    AdapterResult,
    CircuitRecord,
    ComponentFailure,
    ConstructorRecord,
    ConstructorStandingRecord,
    DriverRecord,
    DriverStandingRecord,
    FetchContext,
    RaceRecord,
    ResultRecord,
    SessionRecord,
    StructuredSnapshot,
)
from app.sources.errors import ErrorKind, SourceError, SourceParseError
from app.sources.http import BoundHttp
from app.sources.normalize import clean_text, parse_iso_date, parse_utc_instant

logger = logging.getLogger(__name__)

SLUG = "jolpica-f1"
PAGE_LIMIT = 100  # Jolpica's maximum page size
MAX_PAGES = 10

_SESSION_KEYS: dict[str, SessionType] = {
    "FirstPractice": SessionType.FP1,
    "SecondPractice": SessionType.FP2,
    "ThirdPractice": SessionType.FP3,
    "SprintQualifying": SessionType.SPRINT_QUALIFYING,
    "SprintShootout": SessionType.SPRINT_QUALIFYING,
    "Sprint": SessionType.SPRINT,
    "Qualifying": SessionType.QUALIFYING,
}


# --- raw payload models (validate the external boundary; unknown fields are ignored) -----


class _Raw(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _Location(_Raw):
    lat: str | None = None
    long: str | None = None
    locality: str | None = None
    country: str | None = None


class _Circuit(_Raw):
    circuitId: str
    circuitName: str
    Location: _Location | None = None


class _SessionTime(_Raw):
    date: str
    time: str | None = None


class _Driver(_Raw):
    driverId: str
    code: str | None = None
    url: str | None = None
    givenName: str
    familyName: str
    nationality: str | None = None


class _Constructor(_Raw):
    constructorId: str
    url: str | None = None
    name: str
    nationality: str | None = None


class _Race(_Raw):
    season: str
    round: str
    raceName: str
    date: str
    time: str | None = None
    Circuit: _Circuit | None = None


class _ResultRow(_Raw):
    position: str | None = None
    points: str
    Driver: _Driver
    Constructor: _Constructor
    grid: str | None = None
    laps: str | None = None
    status: str | None = None


class _DriverStandingRow(_Raw):
    position: str
    points: str
    wins: str
    Driver: _Driver


class _ConstructorStandingRow(_Raw):
    position: str
    points: str
    wins: str
    Constructor: _Constructor


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def _points(value: str) -> Decimal:
    """Finite, non-negative decimal; anything else makes the row invalid."""
    try:
        points = Decimal(value)
    except InvalidOperation:
        raise ValueError("invalid points") from None
    if not points.is_finite() or points < 0:
        raise ValueError("invalid points")
    return points


def _driver(raw: _Driver) -> DriverRecord:
    code = clean_text(raw.code)
    return DriverRecord(
        external_id=raw.driverId,
        given_name=raw.givenName,
        family_name=raw.familyName,
        # The schema stores 3-letter codes only; anything else is dropped, not guessed.
        code=code if code and len(code) == 3 else None,
        nationality=clean_text(raw.nationality),
        url=clean_text(raw.url),
    )


def _constructor(raw: _Constructor) -> ConstructorRecord:
    return ConstructorRecord(
        external_id=raw.constructorId,
        name=raw.name,
        nationality=clean_text(raw.nationality),
        url=clean_text(raw.url),
    )


def _decimal_or_none(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


def parse_race(raw: dict[str, Any]) -> RaceRecord:
    race = _Race.model_validate(raw)
    race_date = parse_iso_date(race.date)
    if race_date is None:
        raise ValueError("invalid race date")

    circuit = None
    if race.Circuit is not None:
        loc = race.Circuit.Location or _Location()
        lat, lon = _decimal_or_none(loc.lat), _decimal_or_none(loc.long)
        if lat is not None and not -90 <= lat <= 90:
            lat = None
        if lon is not None and not -180 <= lon <= 180:
            lon = None
        circuit = CircuitRecord(
            external_id=race.Circuit.circuitId,
            name=race.Circuit.circuitName,
            locality=clean_text(loc.locality),
            country=clean_text(loc.country),
            latitude=lat,
            longitude=lon,
        )

    sessions: list[SessionRecord] = []
    for key, session_type in _SESSION_KEYS.items():
        block = raw.get(key)
        if not isinstance(block, dict):
            continue
        try:
            when = _SessionTime.model_validate(block)
        except ValidationError:
            continue
        starts_at = parse_utc_instant(when.date, when.time)
        if starts_at is not None:  # no published time => no session row; never fabricate one
            sessions.append(SessionRecord(session_type, starts_at))
    race_start = parse_utc_instant(race.date, race.time)
    if race_start is not None:
        sessions.append(SessionRecord(SessionType.RACE, race_start))

    return RaceRecord(
        season=int(race.season),
        round_number=int(race.round),
        name=race.raceName,
        race_date=race_date,
        circuit=circuit,
        sessions=tuple(sessions),
    )


class JolpicaAdapter:
    slug = SLUG

    def __init__(self, http: BoundHttp, *, base_url: str, season: str = "current") -> None:
        self._http = http
        self._base = base_url.rstrip("/")
        self._season = season

    async def fetch(self, ctx: FetchContext) -> AdapterResult:
        result = AdapterResult()
        snapshot = StructuredSnapshot()
        result.structured = snapshot

        # Required component: failure here propagates as a total failure of this source.
        snapshot.races = await self._fetch_schedule(result)
        known_rounds = {(r.season, r.round_number) for r in snapshot.races}
        if not snapshot.races:
            result.requests_made = self._http.requests_made
            return result  # successful check, nothing published for this season yet

        # Optional components, fetched politely and in order. Stop early if throttled/blocked.
        components = (
            ("results", self._fetch_results),
            ("driver_standings", self._fetch_driver_standings),
            ("constructor_standings", self._fetch_constructor_standings),
        )
        stop_reason: SourceError | None = None
        for name, fetcher in components:
            if stop_reason is not None:
                result.failures.append(
                    ComponentFailure(name, stop_reason.kind, f"Skipped after earlier failure: {stop_reason.message}")
                )
                continue
            try:
                await fetcher(result, snapshot, known_rounds)
            except SourceError as exc:
                result.failures.append(ComponentFailure(name, exc.kind, exc.message))
                if exc.kind in (ErrorKind.RATE_LIMITED, ErrorKind.BLOCKED):
                    stop_reason = exc
        result.requests_made = self._http.requests_made
        return result

    # --- fetching ------------------------------------------------------------------------

    async def _get_json(self, path: str, offset: int | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": PAGE_LIMIT}
        if offset is not None:
            params["offset"] = offset
        response = await self._http.get(f"{self._base}/{path}", params=params, accept="application/json")
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("MRData"), dict):
            raise SourceParseError("Response is not an Ergast-style MRData document.")
        return payload["MRData"]

    async def _fetch_pages(self, path: str, table_key: str, list_key: str) -> list[dict[str, Any]]:
        """Collect ``MRData[table_key][list_key]`` across pages. Raises if pagination is incomplete."""
        rows: list[dict[str, Any]] = []
        offset = 0
        for _ in range(MAX_PAGES):
            mr = await self._get_json(path, offset)
            table = mr.get(table_key)
            page = table.get(list_key) if isinstance(table, dict) else None
            if not isinstance(page, list):
                raise SourceParseError(f"Response is missing {table_key}.{list_key}.")
            try:
                total = int(mr["total"])
            except (KeyError, ValueError, TypeError):
                raise SourceParseError("Response has no valid 'total'.") from None
            rows.extend(page)
            offset += PAGE_LIMIT
            if offset >= total:
                return rows
        raise SourceError(ErrorKind.BUDGET, f"More than {MAX_PAGES} pages for {path}; stopped.")

    async def _fetch_schedule(self, result: AdapterResult) -> list[RaceRecord]:
        raw_races = await self._fetch_pages(f"{self._season}.json", "RaceTable", "Races")
        races: dict[tuple[int, int], RaceRecord] = {}
        for raw in raw_races:
            try:
                record = parse_race(raw)
            except (ValidationError, ValueError, TypeError):
                result.invalid_records += 1
                continue
            key = (record.season, record.round_number)
            if key in races:
                result.invalid_records += 1
                result.warnings.append(f"Duplicate race for season {key[0]} round {key[1]} ignored.")
                continue
            races[key] = record
        if raw_races and not races:
            raise SourceParseError("Schedule was returned but no race could be parsed.")
        return list(races.values())

    async def _fetch_results(
        self, result: AdapterResult, snapshot: StructuredSnapshot, known_rounds: set[tuple[int, int]]
    ) -> None:
        raw_races = await self._fetch_pages(f"{self._season}/results.json", "RaceTable", "Races")
        collected: dict[tuple[int, int, str], ResultRecord] = {}
        invalid = 0
        for raw_race in raw_races:  # a race's rows may be split across pages: merged by key below
            try:
                season, round_number = int(raw_race["season"]), int(raw_race["round"])
                rows = raw_race["Results"]
                if not isinstance(rows, list):
                    raise TypeError
            except (KeyError, ValueError, TypeError):
                invalid += 1
                continue
            if (season, round_number) not in known_rounds:
                invalid += len(rows)
                result.warnings.append(f"Results for unknown round {season}/{round_number} ignored.")
                continue
            for raw_row in rows:
                try:
                    row = _ResultRow.model_validate(raw_row)
                    record = ResultRecord(
                        season=season,
                        round_number=round_number,
                        driver=_driver(row.Driver),
                        constructor=_constructor(row.Constructor),
                        position=_int(row.position),
                        points=_points(row.points),
                        status=clean_text(row.status),
                        grid_position=_int(row.grid),
                        laps=_int(row.laps),
                    )
                    if (record.position is not None and record.position < 1) or any(
                        v is not None and v < 0 for v in (record.grid_position, record.laps)
                    ):
                        raise ValueError("out-of-range value")
                except (ValidationError, ValueError, TypeError):
                    invalid += 1
                    continue
                key = (season, round_number, record.driver.external_id)
                if key in collected:
                    invalid += 1
                    result.warnings.append(
                        f"Duplicate result for {record.driver.external_id} in round {season}/{round_number} ignored."
                    )
                    continue
                collected[key] = record
        result.invalid_records += invalid
        snapshot.results = list(collected.values())
        snapshot.results_complete = True

    async def _standings(self, kind: str) -> tuple[int, int, list[dict[str, Any]]] | None:
        """Latest standings: (season, round, rows) or None when none are published yet."""
        mr = await self._get_json(f"{self._season}/{kind}.json")
        table = mr.get("StandingsTable")
        lists = table.get("StandingsLists") if isinstance(table, dict) else None
        if not isinstance(lists, list):
            raise SourceParseError("Response is missing StandingsTable.StandingsLists.")
        if not lists:
            return None
        entry = lists[0]
        key = "DriverStandings" if kind == "driverstandings" else "ConstructorStandings"
        try:
            season, round_number, rows = int(entry["season"]), int(entry["round"]), entry[key]
            if not isinstance(rows, list):
                raise TypeError
        except (KeyError, ValueError, TypeError):
            raise SourceParseError("Standings entry is malformed.") from None
        return season, round_number, rows

    async def _fetch_driver_standings(
        self, result: AdapterResult, snapshot: StructuredSnapshot, known_rounds: set[tuple[int, int]]
    ) -> None:
        found = await self._standings("driverstandings")
        if found is None:
            return
        season, round_number, rows = found
        if (season, round_number) not in known_rounds:
            result.warnings.append(f"Driver standings for unknown round {season}/{round_number} ignored.")
            return
        seen: set[str] = set()
        for raw in rows:
            try:
                row = _DriverStandingRow.model_validate(raw)
                position, wins = _int(row.position), _int(row.wins)
                if position is None or position < 1 or wins is None or wins < 0:
                    raise ValueError("out-of-range value")
                record = DriverStandingRecord(
                    season, round_number, _driver(row.Driver), position, _points(row.points), wins
                )
            except (ValidationError, ValueError, TypeError):
                result.invalid_records += 1
                continue
            if record.driver.external_id in seen:
                result.invalid_records += 1
                continue
            seen.add(record.driver.external_id)
            snapshot.driver_standings.append(record)

    async def _fetch_constructor_standings(
        self, result: AdapterResult, snapshot: StructuredSnapshot, known_rounds: set[tuple[int, int]]
    ) -> None:
        found = await self._standings("constructorstandings")
        if found is None:
            return
        season, round_number, rows = found
        if (season, round_number) not in known_rounds:
            result.warnings.append(f"Constructor standings for unknown round {season}/{round_number} ignored.")
            return
        seen: set[str] = set()
        for raw in rows:
            try:
                row = _ConstructorStandingRow.model_validate(raw)
                position, wins = _int(row.position), _int(row.wins)
                if position is None or position < 1 or wins is None or wins < 0:
                    raise ValueError("out-of-range value")
                record = ConstructorStandingRecord(
                    season, round_number, _constructor(row.Constructor), position, _points(row.points), wins
                )
            except (ValidationError, ValueError, TypeError):
                result.invalid_records += 1
                continue
            if record.constructor.external_id in seen:
                result.invalid_records += 1
                continue
            seen.add(record.constructor.external_id)
            snapshot.constructor_standings.append(record)
