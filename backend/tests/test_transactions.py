"""Transaction behaviour of the session helpers: commit on success, roll back on failure."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.enums import RefreshTrigger
from app.db.models import Source, SourceItem
from app.db.repositories import refresh_runs as runs_repo
from app.db.repositories import source_items as items_repo
from tests.factories import item_upsert, make_source


async def count(database, model) -> int:
    async with database.sessionmaker() as s:  # a separate connection: sees committed data only
        return await s.scalar(select(func.count()).select_from(model))


async def test_session_scope_commits_on_success(database):
    async with database.session_scope() as session:
        await make_source(session, slug="committed")

    assert await count(database, Source) == 1


async def test_session_scope_rolls_back_on_exception(database):
    with pytest.raises(RuntimeError, match="boom"):
        async with database.session_scope() as session:
            await make_source(session, slug="never-committed")
            raise RuntimeError("boom")

    assert await count(database, Source) == 0


async def test_failure_midway_rolls_back_the_whole_unit_of_work(database):
    """A refresh that persists items and then hits a constraint violation leaves nothing behind."""
    async with database.session_scope() as session:
        source = await make_source(session)

    with pytest.raises(IntegrityError):
        async with database.session_scope() as session:
            await runs_repo.start_run(session, RefreshTrigger.MANUAL)
            await items_repo.upsert_observed_item(session, item_upsert(source.id))
            # An invalid row: the title is blank, violating a CHECK constraint.
            session.add(SourceItem(source_id=source.id, canonical_url="https://x.test/bad", title=" ", content_hash="h"))
            await session.flush()

    assert await count(database, SourceItem) == 0
    from app.db.models import RefreshRun

    assert await count(database, RefreshRun) == 0


async def test_uncommitted_work_is_invisible_to_other_sessions_until_commit(database):
    async with database.sessionmaker() as writer:
        await make_source(writer, slug="pending")
        assert await count(database, Source) == 0  # flushed but not committed
        await writer.commit()
    assert await count(database, Source) == 1


async def test_session_stays_usable_after_a_handled_constraint_violation(database):
    async with database.session_scope() as session:
        await make_source(session, slug="dup")
        with pytest.raises(IntegrityError):
            async with session.begin_nested():  # savepoint isolates the failure
                await make_source(session, slug="dup")
        await make_source(session, slug="other")  # outer transaction continues

    assert await count(database, Source) == 2


async def test_session_scope_rolls_back_on_cancellation(database):
    import asyncio

    async def work():
        async with database.session_scope() as session:
            await make_source(session, slug="cancelled")
            await asyncio.sleep(30)

    task = asyncio.create_task(work())
    await asyncio.sleep(0.5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert await count(database, Source) == 0
