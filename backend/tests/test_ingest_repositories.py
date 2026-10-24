"""Persistence of structured data, run bookkeeping, and the per-source result table."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.enums import ErrorKind, RefreshStatus, RefreshTrigger, SourceRunStatus
from app.db.models import (
    Circuit,
    Constructor,
    ConstructorStanding,
    Driver,
    DriverStanding,
    Race,
    RaceResult,
    RaceSession,
    RefreshRun,
    RefreshRunSource,
    Season,
)
from app.db.repositories import f1_data
from app.db.repositories import refresh_runs as runs_repo
from app.schemas.refresh import RefreshRunFinish
from app.sources.base import FetchContext
from app.sources.jolpica import JolpicaAdapter
from tests.factories import T0, make_source
from tests.support import JOLPICA_HOST, FakeJolpica, FakeWeb, make_client, policy


async def count(session, model) -> int:
    return await session.scalar(select(func.count()).select_from(model))


async def snapshot_from(fake: FakeJolpica | None = None):
    web = FakeWeb()
    if fake is not None:
        web.jolpica = fake
        web.handlers[0] = fake
    client, _ = make_client(web, max_retries=0)
    adapter = JolpicaAdapter(client.bind(policy(JOLPICA_HOST)), base_url=f"https://{JOLPICA_HOST}/ergast/f1", season="2099")
    result = await adapter.fetch(FetchContext(since=None, limit=100))
    await client.aclose()
    return result.structured


# --- structured data -------------------------------------------------------------------


async def test_first_persist_creates_normalized_rows_with_provenance(session):
    source = await make_source(session)
    snap = await snapshot_from()
    counts = await f1_data.persist_snapshot(session, snap, source_id=source.id, fetched_at=T0)
    await session.commit()

    assert counts.new == snap.record_count and counts.updated == 0 and counts.unchanged == 0
    assert await count(session, Season) == 1
    assert await count(session, Race) == 3 and await count(session, Circuit) == 3
    assert await count(session, Driver) == 4 and await count(session, Constructor) == 2
    assert await count(session, RaceResult) == 8
    assert await count(session, DriverStanding) == 4 and await count(session, ConstructorStanding) == 2
    assert await count(session, RaceSession) == 5 + 5  # race 3 has no published times
    race = (await session.scalars(select(Race).where(Race.round_number == 1))).one()
    assert race.source_id == source.id and race.fetched_at == T0 and race.status == "completed"
    r3 = (await session.scalars(select(Race).where(Race.round_number == 3))).one()
    assert r3.status == "scheduled"


async def test_repeating_the_same_snapshot_creates_no_duplicates_and_writes_nothing(session):
    source = await make_source(session)
    snap = await snapshot_from()
    await f1_data.persist_snapshot(session, snap, source_id=source.id, fetched_at=T0)
    before = {m: await count(session, m) for m in (Race, RaceResult, RaceSession, Driver, DriverStanding)}

    again = await f1_data.persist_snapshot(session, snap, source_id=source.id, fetched_at=T0 + timedelta(days=1))
    await session.commit()

    assert (again.new, again.updated, again.unchanged) == (0, 0, snap.record_count)
    assert before == {m: await count(session, m) for m in before}
    race = (await session.scalars(select(Race).where(Race.round_number == 1))).one()
    assert race.fetched_at == T0  # untouched: unchanged rows are not rewritten


async def test_changed_results_update_in_place_and_only_those_rows(session):
    source = await make_source(session)
    await f1_data.persist_snapshot(session, await snapshot_from(), source_id=source.id, fetched_at=T0)

    fake = FakeJolpica()  # post-race penalty: alpha and bravo swap places in round 1
    rows = fake.results["MRData"]["RaceTable"]["Races"][0]["Results"]
    rows[0]["position"], rows[1]["position"] = "2", "1"
    rows[0]["points"], rows[1]["points"] = "18", "25"
    counts = await f1_data.persist_snapshot(
        session, await snapshot_from(fake), source_id=source.id, fetched_at=T0 + timedelta(days=1))
    await session.commit()

    assert counts.updated == 2 and counts.new == 0
    alpha = (await session.execute(
        select(RaceResult).join(Driver).join(Race).where(Driver.external_id == "alpha", Race.round_number == 1))).scalar_one()
    assert alpha.position == 2 and alpha.points == Decimal("18") and alpha.fetched_at == T0 + timedelta(days=1)
    assert await count(session, RaceResult) == 8


async def test_new_round_results_are_added_and_race_marked_completed(session):
    source = await make_source(session)
    fake = FakeJolpica()  # first ingestion: only round 1 has results
    fake.results["MRData"]["RaceTable"]["Races"] = fake.results["MRData"]["RaceTable"]["Races"][:1]
    await f1_data.persist_snapshot(session, await snapshot_from(fake), source_id=source.id, fetched_at=T0)
    assert (await session.scalars(select(Race.status).where(Race.round_number == 2))).one() == "scheduled"

    counts = await f1_data.persist_snapshot(  # later: round 2 results are published
        session, await snapshot_from(FakeJolpica()), source_id=source.id, fetched_at=T0 + timedelta(days=7))
    assert counts.new >= 4 and (await session.scalars(select(Race.status).where(Race.round_number == 2))).one() == "completed"


async def test_failed_results_fetch_does_not_flip_completed_races_back(session):
    source = await make_source(session)
    await f1_data.persist_snapshot(session, await snapshot_from(), source_id=source.id, fetched_at=T0)

    fake = FakeJolpica()
    fake.fail["results"] = 500
    snap = await snapshot_from(fake)
    assert not snap.results_complete
    await f1_data.persist_snapshot(session, snap, source_id=source.id, fetched_at=T0 + timedelta(days=1))
    await session.commit()

    statuses = (await session.scalars(select(Race.status).order_by(Race.round_number))).all()
    assert statuses == ["completed", "completed", "scheduled"]
    assert await count(session, RaceResult) == 8  # earlier results kept


async def test_calendar_change_updates_the_race_and_a_session_time_change_is_an_update(session):
    source = await make_source(session)
    await f1_data.persist_snapshot(session, await snapshot_from(), source_id=source.id, fetched_at=T0)

    fake = FakeJolpica()
    races = fake.schedule["MRData"]["RaceTable"]["Races"]
    races[2]["raceName"] = "Futurestadt Grand Prix (renamed)"
    races[0]["Qualifying"]["time"] = "06:00:00Z"
    counts = await f1_data.persist_snapshot(session, await snapshot_from(fake), source_id=source.id, fetched_at=T0)
    assert counts.updated == 2
    assert (await session.scalars(select(Race.name).where(Race.round_number == 3))).one().endswith("(renamed)")


async def test_duplicate_natural_keys_in_one_snapshot_do_not_break_the_upsert(session):
    source = await make_source(session)
    snap = await snapshot_from()
    snap.results.append(snap.results[0])  # same (race, driver) twice
    counts = await f1_data.persist_snapshot(session, snap, source_id=source.id, fetched_at=T0)
    assert await count(session, RaceResult) == 8 and counts.new == snap.record_count - 1


async def test_empty_snapshot_writes_nothing(session):
    source = await make_source(session)
    counts = await f1_data.persist_snapshot(session, type(await snapshot_from())(), source_id=source.id, fetched_at=T0)
    assert counts.total == 0 and await count(session, Season) == 0


# --- run bookkeeping -------------------------------------------------------------------


async def test_run_creation_lock_is_exclusive_between_transactions(database):
    async with database.sessionmaker() as first, database.sessionmaker() as second:
        assert await runs_repo.try_lock_run_creation(first) is True
        assert await runs_repo.try_lock_run_creation(second) is False  # held by `first`
        await first.rollback()
        assert await runs_repo.try_lock_run_creation(second) is True


async def test_stale_running_runs_are_closed_as_failed_but_fresh_ones_are_kept(session):
    stale = await runs_repo.start_run(session, RefreshTrigger.SCHEDULED, started_at=T0)
    fresh = await runs_repo.start_run(session, RefreshTrigger.MANUAL, started_at=T0 + timedelta(hours=2))
    closed = await runs_repo.fail_stale_runs(session, older_than=T0 + timedelta(hours=1), now=T0 + timedelta(hours=3))
    await session.refresh(stale)
    await session.refresh(fresh)

    assert closed == 1
    assert stale.status == "failed" and stale.finished_at == T0 + timedelta(hours=3)
    assert stale.errors[0]["message"].startswith("Run did not finish")
    assert fresh.status == "running"
    assert (await runs_repo.get_active_run(session)).id == fresh.id


async def test_get_active_run_is_none_when_everything_finished(session):
    assert await runs_repo.get_active_run(session) is None


# --- refresh_run_sources constraints ---------------------------------------------------


async def _run_and_source(session):
    return await runs_repo.start_run(session, RefreshTrigger.MANUAL, started_at=T0), await make_source(session)


async def test_source_result_records_a_failure_with_its_reason(session):
    run, source = await _run_and_source(session)
    row = await runs_repo.add_source_result(
        session, run_id=run.id, source_id=source.id, status=SourceRunStatus.FAILED,
        started_at=T0, finished_at=T0 + timedelta(seconds=2), error_kind=ErrorKind.TIMEOUT,
        error_message="x" * 900, warnings=["w"] * 50,
    )
    assert row.error_kind == "timeout" and len(row.error_message) == 500 and len(row.warnings) == 20


@pytest.mark.parametrize(
    "kwargs, constraint",
    [
        ({"status": SourceRunStatus.FAILED}, "error_message_iff_failed_or_partial"),   # failure without a reason
        ({"status": SourceRunStatus.PARTIAL}, "error_message_iff_failed_or_partial"),
        ({"status": SourceRunStatus.SUCCESS, "error_message": "oops"}, "error_message_iff_failed_or_partial"),
        ({"status": SourceRunStatus.EMPTY, "error_message": "oops"}, "error_message_iff_failed_or_partial"),
        ({"status": SourceRunStatus.FAILED, "error_message": "m", "error_kind": "mystery"}, "ck_refresh_run_sources_error_kind"),
        ({"status": SourceRunStatus.NO_CHANGES, "items_new": -1}, "counts_non_negative"),
    ],
)
async def test_source_result_check_constraints(session, kwargs, constraint):
    run, source = await _run_and_source(session)
    with pytest.raises(IntegrityError) as excinfo:
        async with session.begin_nested():
            row = RefreshRunSource(refresh_run_id=run.id, source_id=source.id, started_at=T0, finished_at=T0)
            for key, value in kwargs.items():
                setattr(row, key, value.value if hasattr(value, "value") else value)
            session.add(row)
            await session.flush()
    assert constraint in str(excinfo.value.orig)


async def test_one_result_per_source_per_run_and_cascade_on_run_delete(session):
    run, source = await _run_and_source(session)
    await runs_repo.add_source_result(session, run_id=run.id, source_id=source.id, status=SourceRunStatus.EMPTY,
                                      started_at=T0, finished_at=T0)
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await runs_repo.add_source_result(session, run_id=run.id, source_id=source.id,
                                              status=SourceRunStatus.EMPTY, started_at=T0, finished_at=T0)
    await runs_repo.finish_run(session, run.id, RefreshRunFinish(status=RefreshStatus.SUCCESS))
    await session.commit()
    loaded = await runs_repo.get_run_with_sources(session, run.id)
    assert [r.status for r in loaded.source_results] == ["empty"] and loaded.source_results[0].source.id == source.id

    await session.delete(loaded)
    await session.commit()
    assert await count(session, RefreshRunSource) == 0 and await count(session, RefreshRun) == 0


async def test_a_source_with_run_history_cannot_be_deleted(session):
    run, source = await _run_and_source(session)
    await runs_repo.add_source_result(session, run_id=run.id, source_id=source.id, status=SourceRunStatus.EMPTY,
                                      started_at=T0, finished_at=T0)
    await session.commit()
    with pytest.raises(IntegrityError):
        await session.delete(source)
        await session.flush()
    await session.rollback()
