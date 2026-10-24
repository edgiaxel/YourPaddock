import copy
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest

from app.db.enums import ErrorKind, SessionType
from app.sources import jolpica
from app.sources.base import FetchContext
from app.sources.errors import SourceError
from app.sources.jolpica import JolpicaAdapter
from tests.support import JOLPICA_HOST, FakeJolpica, FakeWeb, make_client, policy

BASE = f"https://{JOLPICA_HOST}/ergast/f1"
CTX = FetchContext(since=None, limit=100)


def build(web_or_handler, *, max_requests=20, season="2099"):
    handler = web_or_handler if callable(web_or_handler) else web_or_handler
    client, clock = make_client(handler, max_retries=0)
    adapter = JolpicaAdapter(client.bind(policy(JOLPICA_HOST, max_requests=max_requests)), base_url=BASE, season=season)
    return adapter, client


async def fetch(jolpica_fake: FakeJolpica | None = None, **kw):
    fake = jolpica_fake or FakeJolpica()
    adapter, client = build(FakeWeb_with(fake), **kw)
    try:
        return await adapter.fetch(CTX), fake
    finally:
        await client.aclose()


def FakeWeb_with(fake: FakeJolpica) -> FakeWeb:
    web = FakeWeb()
    web.jolpica = fake
    web.handlers[0] = fake
    return web


async def test_fetches_calendar_results_and_standings():
    result, fake = await fetch()
    snap = result.structured
    assert [r.name for r in snap.races] == ["Testland Grand Prix", "Sprintville Grand Prix", "Futurestadt Grand Prix"]
    assert len(snap.results) == 8 and len(snap.driver_standings) == 4 and len(snap.constructor_standings) == 2
    assert snap.results_complete and result.failures == [] and result.invalid_records == 0
    assert fake.calls == ["schedule", "results", "driverstandings", "constructorstandings"]
    assert result.requests_made == 4


async def test_race_and_circuit_fields_are_normalized():
    result, _ = await fetch()
    race = result.structured.races[0]
    assert (race.season, race.round_number, race.race_date) == (2099, 1, date(2099, 3, 8))
    assert race.external_id == "2099-1"
    assert race.circuit.external_id == "test_ring" and race.circuit.latitude == Decimal("10.5")
    assert race.circuit.country == "Testland"


async def test_sessions_use_published_utc_times_and_sprint_weekends_map_correctly():
    result, _ = await fetch()
    r1, r2, r3 = result.structured.races
    assert {s.session_type for s in r1.sessions} == {SessionType.FP1, SessionType.FP2, SessionType.FP3,
                                                     SessionType.QUALIFYING, SessionType.RACE}
    assert {s.session_type for s in r2.sessions} == {SessionType.FP1, SessionType.SPRINT_QUALIFYING,
                                                     SessionType.SPRINT, SessionType.QUALIFYING, SessionType.RACE}
    race = next(s for s in r1.sessions if s.session_type == SessionType.RACE)
    assert race.starts_at == datetime(2099, 3, 8, 4, 0, tzinfo=UTC)


async def test_a_race_with_only_a_date_gets_no_invented_session_times():
    result, _ = await fetch()
    r3 = result.structured.races[2]
    assert r3.race_date == date(2099, 4, 12) and r3.sessions == ()


async def test_results_are_decoded_without_computing_anything():
    result, _ = await fetch()
    first = result.structured.results[0]
    assert (first.round_number, first.position, first.points, first.status, first.grid_position, first.laps) == (
        1, 1, Decimal("25"), "Finished", 1, 57)
    assert first.driver.code == "ALP" and first.constructor.name == "Red Test Racing"
    standing = result.structured.driver_standings[0]
    assert (standing.round_number, standing.position, standing.points, standing.wins) == (2, 1, Decimal("43"), 1)


async def test_rows_split_across_result_pages_are_merged_into_complete_races(monkeypatch):
    monkeypatch.setattr(jolpica, "PAGE_LIMIT", 3)  # 8 rows -> 3 pages, splitting race 1 and race 2
    result, fake = await fetch()
    assert fake.calls.count("results") == 3
    per_round = {}
    for row in result.structured.results:
        per_round.setdefault(row.round_number, []).append(row.driver.external_id)
    assert {k: sorted(v) for k, v in per_round.items()} == {
        1: ["alpha", "bravo", "charlie", "delta"], 2: ["alpha", "bravo", "charlie", "delta"]}
    assert result.structured.results_complete


async def test_incomplete_pagination_discards_results_instead_of_storing_half_a_race(monkeypatch):
    monkeypatch.setattr(jolpica, "PAGE_LIMIT", 1)
    monkeypatch.setattr(jolpica, "MAX_PAGES", 3)  # needs 8 pages
    result, _ = await fetch()
    assert result.structured.results == [] and not result.structured.results_complete
    assert [f.component for f in result.failures] == ["results"] and result.failures[0].kind == ErrorKind.BUDGET
    assert len(result.structured.races) == 3 and len(result.structured.driver_standings) == 4  # others survive


async def test_results_failure_is_a_partial_failure_and_other_components_still_load():
    fake = FakeJolpica()
    fake.fail["results"] = 500
    result, _ = await fetch(fake)
    assert [f.component for f in result.failures] == ["results"]
    assert result.failures[0].kind == ErrorKind.HTTP_STATUS
    assert result.structured.results == [] and not result.structured.results_complete
    assert len(result.structured.races) == 3 and len(result.structured.constructor_standings) == 2


async def test_schedule_failure_is_a_total_failure_not_an_empty_result():
    fake = FakeJolpica()
    fake.fail["schedule"] = 503
    adapter, client = build(FakeWeb_with(fake))
    with pytest.raises(SourceError) as excinfo:
        await adapter.fetch(CTX)
    assert excinfo.value.kind == ErrorKind.HTTP_STATUS
    assert fake.calls == ["schedule"]  # nothing else is attempted without a calendar
    await client.aclose()


async def test_rate_limiting_stops_further_requests_and_marks_the_rest_skipped():
    fake = FakeJolpica()
    fake.fail["results"] = 429
    result, fake = await fetch(fake)
    assert fake.calls == ["schedule", "results"]  # standings were not requested after a 429
    assert [f.component for f in result.failures] == ["results", "driver_standings", "constructor_standings"]
    assert result.failures[0].kind == ErrorKind.RATE_LIMITED
    assert all("Skipped" in f.message for f in result.failures[1:])


async def test_network_error_on_a_component_is_recorded_not_raised():
    fake = FakeJolpica()
    fake.fail["driverstandings"] = httpx.ConnectError("boom")
    result, _ = await fetch(fake)
    assert [f.component for f in result.failures] == ["driver_standings"]
    assert result.failures[0].kind == ErrorKind.NETWORK
    assert len(result.structured.constructor_standings) == 2


async def test_a_season_with_no_published_races_is_a_successful_empty_result():
    fake = FakeJolpica()
    fake.schedule["MRData"]["RaceTable"]["Races"] = []
    result, fake = await fetch(fake)
    assert result.structured.races == [] and result.failures == [] and result.discovered == 0
    assert fake.calls == ["schedule"]


async def test_standings_not_yet_published_are_empty_not_an_error():
    fake = FakeJolpica()
    fake.driverstandings["MRData"]["StandingsTable"]["StandingsLists"] = []
    result, _ = await fetch(fake)
    assert result.structured.driver_standings == [] and result.failures == []


async def test_malformed_result_rows_are_dropped_and_counted_but_good_rows_are_kept():
    fake = FakeJolpica()
    rows = fake.results["MRData"]["RaceTable"]["Races"][0]["Results"]
    rows[0]["points"] = "NaN"                       # non-finite
    rows[1]["points"] = "-5"                         # negative
    rows[2]["Driver"].pop("driverId")                # missing required field
    rows[3]["position"] = "0"                        # out of range
    result, _ = await fetch(fake)
    assert result.invalid_records == 4
    assert {r.round_number for r in result.structured.results} == {2} and len(result.structured.results) == 4
    assert len(result.structured.races) == 3


async def test_a_malformed_race_is_dropped_and_its_dependent_rows_are_not_stored():
    fake = FakeJolpica()
    fake.schedule["MRData"]["RaceTable"]["Races"][1]["date"] = "not-a-date"
    result, _ = await fetch(fake)
    assert [r.name for r in result.structured.races] == ["Testland Grand Prix", "Futurestadt Grand Prix"]
    assert {r.round_number for r in result.structured.results} == {1}  # round 2 has no race to attach to
    assert result.structured.driver_standings == []  # standings were "after round 2"
    assert result.invalid_records >= 5 and any("unknown round" in w for w in result.warnings)


async def test_results_for_a_round_missing_from_the_schedule_are_ignored_with_a_warning():
    fake = FakeJolpica()
    fake.schedule["MRData"]["RaceTable"]["Races"] = fake.schedule["MRData"]["RaceTable"]["Races"][:1]
    result, _ = await fetch(fake)
    assert {r.round_number for r in result.structured.results} == {1}
    assert any("unknown round" in w for w in result.warnings) and result.invalid_records >= 4


async def test_duplicate_rows_are_ignored():
    fake = FakeJolpica()
    race = fake.results["MRData"]["RaceTable"]["Races"][0]
    race["Results"].append(copy.deepcopy(race["Results"][0]))
    fake.results["MRData"]["total"] = "9"
    result, _ = await fetch(fake)
    assert len(result.structured.results) == 8 and result.invalid_records == 1
    assert any("Duplicate" in w for w in result.warnings)


async def test_schedule_with_no_parseable_race_is_an_error():
    fake = FakeJolpica()
    for race in fake.schedule["MRData"]["RaceTable"]["Races"]:
        race.pop("raceName")
    adapter, client = build(FakeWeb_with(fake))
    with pytest.raises(SourceError) as excinfo:
        await adapter.fetch(CTX)
    assert excinfo.value.kind == ErrorKind.PARSE
    await client.aclose()


@pytest.mark.parametrize("payload", [{"unexpected": True}, [], {"MRData": {"total": "1"}}, {"MRData": []}])
async def test_non_ergast_payloads_are_parse_errors(payload):
    def handler(request):
        return httpx.Response(200, json=payload)

    adapter, client = build(handler)
    with pytest.raises(SourceError) as excinfo:
        await adapter.fetch(CTX)
    assert excinfo.value.kind == ErrorKind.PARSE
    await client.aclose()


async def test_driver_codes_that_are_not_three_letters_are_dropped_not_guessed():
    fake = FakeJolpica()
    fake.results["MRData"]["RaceTable"]["Races"][0]["Results"][0]["Driver"]["code"] = "TOOLONG"
    result, _ = await fetch(fake)
    assert next(r for r in result.structured.results if r.driver.external_id == "alpha" and r.round_number == 1).driver.code is None
