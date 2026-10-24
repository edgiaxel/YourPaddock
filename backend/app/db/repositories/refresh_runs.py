from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.enums import ErrorKind, RefreshPhase, RefreshStatus, RefreshTrigger, SourceRunStatus
from app.db.models import RefreshRun, RefreshRunSource
from app.schemas.refresh import RefreshRunFinish, RunAnalysisProgress

# Arbitrary constant namespacing our advisory lock. Transaction-scoped locks are safe behind
# Neon's PgBouncer (transaction pooling); session-scoped ones would not be.
_RUN_CREATION_LOCK_KEY = 7_319_204_551
ACTIVE_STATUSES = (RefreshStatus.QUEUED.value, RefreshStatus.RUNNING.value)


class RefreshRunNotFoundError(LookupError):
    pass


class RefreshRunAlreadyFinishedError(RuntimeError):
    pass


async def start_run(
    session: AsyncSession, trigger: RefreshTrigger, *, started_at: datetime | None = None
) -> RefreshRun:
    run = RefreshRun(
        trigger_type=trigger.value,
        status=RefreshStatus.RUNNING.value,
        started_at=started_at or datetime.now(UTC),
        phase=RefreshPhase.FETCHING.value,
    )
    session.add(run)
    await session.flush()
    return run


async def finish_run(session: AsyncSession, run_id: UUID, result: RefreshRunFinish) -> RefreshRun:
    """Close a run exactly once with its final status, counts, and per-source errors."""
    run = await session.scalar(
        select(RefreshRun)
        .where(RefreshRun.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if run is None:
        raise RefreshRunNotFoundError(str(run_id))
    if run.finished_at is not None:
        raise RefreshRunAlreadyFinishedError(str(run_id))

    run.status = result.status.value
    run.finished_at = result.finished_at or datetime.now(UTC)
    run.sources_attempted = result.sources_attempted
    run.items_discovered = result.items_discovered
    run.items_new = result.items_new
    run.items_updated = result.items_updated
    run.items_skipped = result.items_skipped
    run.errors = [error.model_dump(mode="json") for error in result.errors]
    run.summary = result.summary
    run.phase = RefreshPhase.DONE.value
    if result.analysis is not None:
        _apply_analysis(run, result.analysis)
    await session.flush()
    return run


def _apply_analysis(run: RefreshRun, analysis: RunAnalysisProgress) -> None:
    run.items_processed = analysis.items_processed
    run.items_extracted = analysis.items_extracted
    run.extraction_failures = analysis.extraction_failures
    run.extraction_pending = analysis.extraction_pending
    run.analysis_error = analysis.analysis_error


async def update_progress(
    session: AsyncSession, run_id: UUID, *, phase: RefreshPhase, analysis: RunAnalysisProgress | None = None
) -> None:
    """Record progress of a running run so pollers can show it. No-op once the run is closed."""
    run = await session.get(RefreshRun, run_id, with_for_update=True, populate_existing=True)
    if run is None or run.finished_at is not None:
        return
    run.phase = phase.value
    if analysis is not None:
        _apply_analysis(run, analysis)
    await session.flush()


async def get_run(session: AsyncSession, run_id: UUID) -> RefreshRun | None:
    return await session.get(RefreshRun, run_id)


async def get_latest_run(session: AsyncSession) -> RefreshRun | None:
    return await session.scalar(
        select(RefreshRun).order_by(RefreshRun.started_at.desc(), RefreshRun.id).limit(1)
    )


async def try_lock_run_creation(session: AsyncSession) -> bool:
    """Take a transaction-scoped lock so concurrent callers cannot both start a run.

    Returns False if another transaction currently holds it. The lock is released on commit/rollback.
    """
    return bool(
        await session.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": _RUN_CREATION_LOCK_KEY})
    )


async def get_active_run(session: AsyncSession) -> RefreshRun | None:
    return await session.scalar(
        select(RefreshRun)
        .where(RefreshRun.status.in_(ACTIVE_STATUSES))
        .order_by(RefreshRun.started_at.desc(), RefreshRun.id)
        .limit(1)
    )


async def fail_stale_runs(session: AsyncSession, *, older_than: datetime, now: datetime) -> int:
    """Close runs still 'running' after ``older_than`` (e.g. the process was killed) as failed."""
    result = await session.execute(
        update(RefreshRun)
        .where(RefreshRun.status.in_(ACTIVE_STATUSES), RefreshRun.started_at < older_than)
        .values(
            status=RefreshStatus.FAILED.value,
            finished_at=now,
            phase=RefreshPhase.DONE.value,
            errors=[{"source_slug": None, "message": "Run did not finish (process interrupted or timed out)."}],
            summary="Closed as failed: the run never reported completion.",
        )
    )
    return result.rowcount or 0


async def add_source_result(
    session: AsyncSession,
    *,
    run_id: UUID,
    source_id: UUID,
    status: SourceRunStatus,
    started_at: datetime,
    finished_at: datetime,
    requests_made: int = 0,
    items_discovered: int = 0,
    items_new: int = 0,
    items_updated: int = 0,
    items_unchanged: int = 0,
    items_invalid: int = 0,
    error_kind: ErrorKind | None = None,
    error_message: str | None = None,
    warnings: list[str] | None = None,
) -> RefreshRunSource:
    row = RefreshRunSource(
        refresh_run_id=run_id,
        source_id=source_id,
        status=status.value,
        started_at=started_at,
        finished_at=max(finished_at, started_at),
        requests_made=requests_made,
        items_discovered=items_discovered,
        items_new=items_new,
        items_updated=items_updated,
        items_unchanged=items_unchanged,
        items_invalid=items_invalid,
        error_kind=error_kind.value if error_kind else None,
        error_message=error_message[:500] if error_message else None,
        warnings=[w[:300] for w in (warnings or [])[:20]],
    )
    session.add(row)
    await session.flush()
    return row


def _with_sources():
    return selectinload(RefreshRun.source_results).selectinload(RefreshRunSource.source)


async def get_run_with_sources(session: AsyncSession, run_id: UUID) -> RefreshRun | None:
    return await session.scalar(
        select(RefreshRun)
        .where(RefreshRun.id == run_id)
        .options(_with_sources())
        .execution_options(populate_existing=True)
    )


async def get_latest_run_with_sources(session: AsyncSession) -> RefreshRun | None:
    return await session.scalar(
        select(RefreshRun)
        .order_by(RefreshRun.started_at.desc(), RefreshRun.id)
        .limit(1)
        .options(_with_sources())
        .execution_options(populate_existing=True)
    )
