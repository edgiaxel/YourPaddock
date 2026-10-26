"""The one refresh pipeline, shared by the manual API and scheduled jobs.

Sequence for a run:
1. ``start``: under an advisory lock, close dead runs, refuse if one is active (or too recent for
   manual triggers), sync the source registry, create the ``refresh_runs`` row.
2. ``execute``: fetch all enabled sources concurrently (bounded; adapters never write to the DB),
   then persist each source in its OWN transaction and record a ``refresh_run_sources`` row.
3. ``ItemProcessor``: label, link entities, group into stories, bounded model extraction
   (its problems are reported as ``analysis_error`` and never change the run status).
4. Close the run: ``success`` / ``partial_success`` / ``failed``.

A failed fetch is recorded as a failure. It is never treated as "nothing changed": per source the
outcome is exactly one of success, no_changes, empty (successful check, zero items), partial, failed.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.enums import ErrorKind, RefreshPhase, RefreshStatus, RefreshTrigger, SourceRunStatus
from app.db.models import Source
from app.db.repositories import f1_data, refresh_runs as runs_repo, source_items as items_repo
from app.db.repositories import sources as sources_repo
from app.db.repositories.f1_data import UpsertCounts
from app.db.repositories.source_items import ItemOutcome
from app.db.session import Database
from app.schemas.refresh import RefreshError, RefreshRunFinish, RunAnalysisProgress
from app.schemas.sources import SourceItemUpsert
from app.services.item_processing import ItemProcessor, ProcessingReport
from app.sources.base import AdapterResult, FetchContext
from app.sources.errors import SourceError
from app.sources.http import PoliteHttpClient, RetryPolicy
from app.sources.registry import SourceSpec

logger = logging.getLogger(__name__)


class RefreshAlreadyRunningError(RuntimeError):
    def __init__(self, run_id: UUID | None) -> None:
        super().__init__("A refresh is already running.")
        self.run_id = run_id


class RefreshTooSoonError(RuntimeError):
    def __init__(self, retry_after_seconds: int, last_run_id: UUID) -> None:
        super().__init__("A refresh ran very recently.")
        self.retry_after_seconds = retry_after_seconds
        self.last_run_id = last_run_id


class UnknownSourceError(LookupError):
    pass


@dataclass
class _Fetched:
    spec: SourceSpec
    source: Source
    started_at: datetime
    finished_at: datetime
    result: AdapterResult | None = None
    error_kind: ErrorKind | None = None
    error_message: str | None = None
    requests_made: int = 0


@dataclass
class _SourceOutcome:
    status: SourceRunStatus
    slug: str
    counts: UpsertCounts
    error_message: str | None = None


def _analysis_from(report: ProcessingReport) -> RunAnalysisProgress:
    return RunAnalysisProgress(
        items_processed=report.processed,
        items_extracted=report.extracted,
        extraction_failures=report.extraction_failures,
        extraction_pending=report.extraction_pending,
        analysis_error=report.analysis_error[:300] if report.analysis_error else None,
    )


def _analysis_text(analysis: RunAnalysisProgress) -> str:
    text = f" Processed {analysis.items_processed} item(s)"
    if analysis.items_extracted or analysis.extraction_failures or analysis.extraction_pending:
        text += (f"; model extraction: {analysis.items_extracted} done, {analysis.extraction_failures} failed, "
                 f"{analysis.extraction_pending} pending")
    text += "."
    if analysis.analysis_error:
        text += f" Model step: {analysis.analysis_error}"
    return text


def default_http_factory(settings: Settings) -> Callable[[], PoliteHttpClient]:
    def make() -> PoliteHttpClient:
        return PoliteHttpClient(
            user_agent=settings.source_user_agent,
            timeout_seconds=settings.source_http_timeout_seconds,
            max_response_bytes=settings.source_max_response_bytes,
            retry=RetryPolicy(
                max_retries=settings.source_max_retries,
                backoff_seconds=settings.source_retry_backoff_seconds,
            ),
        )

    return make


def build_refresh_service(database: Database, settings: Settings) -> "RefreshService":
    """The production pipeline (registered sources + item processing with the configured model)."""
    from app.ai.factory import build_llm_provider
    from app.sources.registry import default_specs

    processor = ItemProcessor(database, settings, build_llm_provider(settings))
    return RefreshService(database, settings, default_specs(settings), processor=processor)


class RefreshService:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        specs: list[SourceSpec],
        *,
        http_factory: Callable[[], PoliteHttpClient] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        processor: ItemProcessor | None = None,
    ) -> None:
        self._db = database
        self._settings = settings
        self._specs = {spec.slug: spec for spec in specs}
        self._http_factory = http_factory or default_http_factory(settings)
        self._clock = clock
        self._processor = processor
        self._pulse_task: asyncio.Task | None = None

    @property
    def known_slugs(self) -> set[str]:
        return set(self._specs)

    def validate_slugs(self, source_slugs: list[str] | None) -> None:
        unknown = set(source_slugs or []) - self.known_slugs
        if unknown:
            raise UnknownSourceError(", ".join(sorted(unknown)))

    # --- 1. start ---------------------------------------------------------------------------

    async def start(
        self, trigger: RefreshTrigger, *, enforce_cooldown: bool = False
    ) -> UUID:
        """Create the run row, or raise if another run is active / too recent."""
        now = self._clock()
        async with self._db.session_scope() as session:
            if not await runs_repo.try_lock_run_creation(session):
                active = await runs_repo.get_active_run(session)
                raise RefreshAlreadyRunningError(active.id if active else None)

            stale_before = now - timedelta(seconds=self._settings.refresh_stale_run_seconds)
            await runs_repo.fail_stale_runs(session, older_than=stale_before, now=now)

            active = await runs_repo.get_active_run(session)
            if active is not None:
                raise RefreshAlreadyRunningError(active.id)

            if enforce_cooldown and self._settings.refresh_manual_cooldown_seconds > 0:
                last = await runs_repo.get_latest_run(session)
                if last is not None:
                    elapsed = (now - last.started_at).total_seconds()
                    wait = self._settings.refresh_manual_cooldown_seconds - elapsed
                    if wait > 0:
                        raise RefreshTooSoonError(int(wait) + 1, last.id)

            # Keep the DB registry in step with code (terms, attribution) without touching
            # health fields or an operator's enabled/disabled choice.
            for spec in self._specs.values():
                await sources_repo.upsert_source(session, spec.registry, update_enabled=False)

            run = await runs_repo.start_run(session, trigger, started_at=now)
            return run.id

    # --- 2. execute -------------------------------------------------------------------------

    async def run(
        self,
        trigger: RefreshTrigger,
        *,
        source_slugs: list[str] | None = None,
        extraction_limit: int | None = None,
    ) -> UUID:
        run_id = await self.start(trigger)
        await self.execute(run_id, source_slugs=source_slugs, extraction_limit=extraction_limit)
        return run_id

    async def execute(
        self,
        run_id: UUID,
        *,
        source_slugs: list[str] | None = None,
        extraction_limit: int | None = None,
    ) -> None:
        """Run the pipeline for an already-created run. Always closes the run; never raises
        (except cancellation), so it is safe as a background task."""
        try:
            await self._execute(run_id, source_slugs, extraction_limit=extraction_limit)
        except asyncio.CancelledError:
            await self._close_failed(run_id, "Run was cancelled before it finished.")
            raise
        except Exception as exc:  # noqa: BLE001 - last line of defence: the run must not stay 'running'
            logger.exception("Refresh run %s crashed: %s", run_id, type(exc).__name__)
            await self._close_failed(run_id, "Run failed unexpectedly.")

    async def _execute(
        self, run_id: UUID, source_slugs: list[str] | None, *, extraction_limit: int | None = None
    ) -> None:
        self.validate_slugs(source_slugs)
        selected = [s for s in self._specs.values() if source_slugs is None or s.slug in source_slugs]

        async with self._db.session_scope() as session:
            sources = {s.slug: s for s in await sources_repo.list_sources(session)}
        targets = [(spec, sources[spec.slug]) for spec in selected if spec.slug in sources]
        disabled = [spec.slug for spec, src in targets if not src.enabled]
        targets = [(spec, src) for spec, src in targets if src.enabled]

        fetched = await self._fetch_all(targets)
        outcomes = [await self._persist(run_id, item) for item in fetched]
        analysis = await self._analyse(run_id, extraction_limit=extraction_limit)
        await self._finish(run_id, outcomes, disabled, analysis)
        self._schedule_pulse(outcomes)

    def _schedule_pulse(self, outcomes: list[_SourceOutcome]) -> None:
        """Start a briefing after the run is closed, without waiting for the model.

        The HTTP handler already returned. The cron job awaits ``pulse_task`` before exit.
        A disabled model does not start a task and does not replace a saved briefing.
        """
        if self._settings.llm_provider == "none":
            return
        if not outcomes or all(item.status == SourceRunStatus.FAILED for item in outcomes):
            return
        if not any(item.counts.new + item.counts.updated > 0 for item in outcomes):
            return
        from app.services.pulse_service import generate_if_needed

        task = asyncio.create_task(generate_if_needed(self._db, self._settings))
        self._pulse_task = task
        task.add_done_callback(lambda finished: None)

    @property
    def pulse_task(self) -> asyncio.Task | None:
        return self._pulse_task

    async def _analyse(self, run_id: UUID, *, extraction_limit: int | None = None) -> RunAnalysisProgress | None:
        """Label, link and group stored items, then run bounded model extraction.

        Never fails the run: source outcomes decide the run status; analysis problems are
        reported separately (``analysis_error``) and leftover items stay pending.
        """
        if self._processor is None:
            return None

        async def progress(report: ProcessingReport) -> None:
            async with self._db.session_scope() as session:
                await runs_repo.update_progress(session, run_id, phase=RefreshPhase.ANALYSING,
                                                analysis=_analysis_from(report))

        async with self._db.session_scope() as session:
            await runs_repo.update_progress(session, run_id, phase=RefreshPhase.ANALYSING)
        try:
            report = await self._processor.process(progress=progress, extraction_limit=extraction_limit)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Item processing for run %s crashed: %s", run_id, type(exc).__name__)
            return RunAnalysisProgress(analysis_error="Item processing failed unexpectedly.")
        return _analysis_from(report)

    async def _fetch_all(self, targets: list[tuple[SourceSpec, Source]]) -> list[_Fetched]:
        if not targets:
            return []
        http = self._http_factory()
        semaphore = asyncio.Semaphore(self._settings.refresh_max_concurrent_sources)

        async def fetch_one(spec: SourceSpec, source: Source) -> _Fetched:
            async with semaphore:
                started = self._clock()
                bound = http.bind(spec.request_policy)
                try:
                    adapter = spec.build(bound)
                    result = await adapter.fetch(
                        FetchContext(since=source.last_success_at, limit=self._settings.source_max_items_per_run)
                    )
                    return _Fetched(spec, source, started, self._clock(), result=result,
                                    requests_made=bound.requests_made)
                except SourceError as exc:
                    return _Fetched(spec, source, started, self._clock(), error_kind=exc.kind,
                                    error_message=exc.message, requests_made=bound.requests_made)
                except Exception as exc:  # noqa: BLE001 - adapter bug: record, don't crash the run
                    logger.exception("Adapter %s crashed: %s", spec.slug, type(exc).__name__)
                    return _Fetched(spec, source, started, self._clock(), error_kind=ErrorKind.INTERNAL,
                                    error_message="Unexpected error while reading the source.",
                                    requests_made=bound.requests_made)

        try:
            tasks = {asyncio.ensure_future(fetch_one(spec, src)): (spec, src) for spec, src in targets}
            done, pending = await asyncio.wait(tasks, timeout=self._settings.refresh_run_timeout_seconds)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            results: list[_Fetched] = []
            for task, (spec, src) in tasks.items():
                if task in done and not task.cancelled():
                    results.append(task.result())
                else:
                    now = self._clock()
                    results.append(
                        _Fetched(spec, src, now, now, error_kind=ErrorKind.TIMEOUT,
                                 error_message="Source check did not finish within the run time limit.")
                    )
            return results
        finally:
            await http.aclose()

    async def _persist(self, run_id: UUID, fetched: _Fetched) -> _SourceOutcome:
        slug = fetched.spec.slug
        if fetched.result is None:
            return await self._record_failure(run_id, fetched, fetched.error_kind or ErrorKind.INTERNAL,
                                              fetched.error_message or "Source check failed.")
        try:
            async with self._db.session_scope() as session:
                counts = await self._store(session, fetched)
                outcome = self._classify(fetched.result, counts, slug)
                result = fetched.result
                await runs_repo.add_source_result(
                    session,
                    run_id=run_id,
                    source_id=fetched.source.id,
                    status=outcome.status,
                    started_at=fetched.started_at,
                    finished_at=fetched.finished_at,
                    requests_made=fetched.requests_made or result.requests_made,
                    items_discovered=result.discovered,
                    items_new=counts.new,
                    items_updated=counts.updated,
                    items_unchanged=counts.unchanged,
                    items_invalid=result.invalid_records,
                    error_kind=self._first_error_kind(result) if outcome.error_message else None,
                    error_message=outcome.error_message,
                    warnings=result.warnings,
                )
                if outcome.status == SourceRunStatus.PARTIAL:
                    # Keep last_success_at: only a fully clean check counts as a success.
                    await sources_repo.record_source_failure(
                        session, fetched.source.id, outcome.error_message or "Partial failure.",
                        at=fetched.finished_at,
                    )
                else:
                    await sources_repo.record_source_success(session, fetched.source.id, at=fetched.finished_at)
            logger.info("source=%s status=%s new=%d updated=%d unchanged=%d invalid=%d", slug,
                        outcome.status, counts.new, counts.updated, counts.unchanged, fetched.result.invalid_records)
            return outcome
        except ValidationError:
            logger.error("Source %s produced data that failed validation", slug)
            return await self._record_failure(run_id, fetched, ErrorKind.PARSE,
                                              "Fetched data failed validation and was not stored.")
        except (SQLAlchemyError, OSError) as exc:
            # Storing failed: that source's transaction was rolled back as a whole.
            logger.error("Persisting source %s failed: %s", slug, type(exc).__name__)
            return await self._record_failure(run_id, fetched, ErrorKind.DATABASE,
                                              "Data was fetched but could not be stored.")

    async def _store(self, session, fetched: _Fetched) -> UpsertCounts:
        result = fetched.result
        assert result is not None
        counts = UpsertCounts()
        for item in result.items:
            upsert = items_repo.upsert_observed_item(
                session,
                SourceItemUpsert(
                    source_id=fetched.source.id,
                    external_id=item.external_id,
                    canonical_url=item.canonical_url,
                    title=item.title,
                    author=item.author,
                    published_at=item.published_at,
                    content_hash=item.content_hash,
                    normalized_text=item.normalized_text,
                    raw_metadata=item.raw_metadata,
                    item_type=item.item_type,
                    language=item.language,
                    observed_at=fetched.finished_at,  # retrieval time, separate from published_at
                ),
            )
            outcome = (await upsert).outcome
            if outcome == ItemOutcome.NEW:
                counts.new += 1
            elif outcome == ItemOutcome.UPDATED:
                counts.updated += 1
            else:
                counts.unchanged += 1
        if result.structured is not None:
            counts.add(
                await f1_data.persist_snapshot(
                    session, result.structured, source_id=fetched.source.id, fetched_at=fetched.finished_at
                )
            )
        return counts

    @staticmethod
    def _first_error_kind(result: AdapterResult) -> ErrorKind:
        return result.failures[0].kind if result.failures else ErrorKind.PARSE

    @staticmethod
    def _classify(result: AdapterResult, counts: UpsertCounts, slug: str) -> _SourceOutcome:
        problems: list[str] = [f"{f.component}: {f.message}" for f in result.failures]
        if result.invalid_records:
            problems.append(f"{result.invalid_records} record(s) were malformed and skipped")
        if problems:
            return _SourceOutcome(SourceRunStatus.PARTIAL, slug, counts, "; ".join(problems)[:500])
        if result.discovered == 0:
            return _SourceOutcome(SourceRunStatus.EMPTY, slug, counts)
        if counts.new + counts.updated > 0:
            return _SourceOutcome(SourceRunStatus.SUCCESS, slug, counts)
        return _SourceOutcome(SourceRunStatus.NO_CHANGES, slug, counts)

    async def _record_failure(
        self, run_id: UUID, fetched: _Fetched, kind: ErrorKind, message: str
    ) -> _SourceOutcome:
        """Record a failed check and update source health. Previous data is left untouched."""
        slug = fetched.spec.slug
        try:
            async with self._db.session_scope() as session:
                await runs_repo.add_source_result(
                    session, run_id=run_id, source_id=fetched.source.id, status=SourceRunStatus.FAILED,
                    started_at=fetched.started_at, finished_at=fetched.finished_at,
                    requests_made=fetched.requests_made, error_kind=kind, error_message=message,
                )
                await sources_repo.record_source_failure(session, fetched.source.id, message,
                                                         at=fetched.finished_at)
        except (SQLAlchemyError, OSError) as exc:
            logger.error("Could not record failure for source %s: %s", slug, type(exc).__name__)
        logger.warning("source=%s status=failed kind=%s", slug, kind)
        return _SourceOutcome(SourceRunStatus.FAILED, slug, UpsertCounts(), message)

    # --- 3. finish --------------------------------------------------------------------------

    async def _finish(
        self, run_id: UUID, outcomes: list[_SourceOutcome], disabled: list[str],
        analysis: RunAnalysisProgress | None = None,
    ) -> None:
        failed = [o for o in outcomes if o.status == SourceRunStatus.FAILED]
        partial = [o for o in outcomes if o.status == SourceRunStatus.PARTIAL]
        total = UpsertCounts()
        for o in outcomes:
            total.add(o.counts)

        if not outcomes:
            status, text = RefreshStatus.FAILED, "No enabled sources to refresh."
        elif len(failed) == len(outcomes):
            status, text = RefreshStatus.FAILED, "Every source check failed."
        elif failed or partial:
            status, text = RefreshStatus.PARTIAL_SUCCESS, "Some sources failed or returned incomplete data."
        else:
            status, text = RefreshStatus.SUCCESS, "All sources checked."

        errors = [RefreshError(source_slug=o.slug, message=o.error_message or "Failed.")
                  for o in (*failed, *partial)]
        if not outcomes:
            errors = [RefreshError(message=text)]
        counts_text = f"{total.new} new, {total.updated} updated, {total.unchanged} unchanged"
        disabled_text = f" Skipped disabled: {', '.join(disabled)}." if disabled else ""
        if analysis is not None:
            disabled_text += _analysis_text(analysis)
        async with self._db.session_scope() as session:
            await runs_repo.finish_run(
                session, run_id,
                RefreshRunFinish(
                    status=status,
                    sources_attempted=len(outcomes),
                    items_discovered=total.total,
                    items_new=total.new,
                    items_updated=total.updated,
                    items_skipped=total.unchanged,
                    errors=errors,
                    summary=f"{text} {counts_text}.{disabled_text}",
                    finished_at=self._clock(),
                    analysis=analysis,
                ),
            )

    async def _close_failed(self, run_id: UUID, message: str) -> None:
        try:
            async with self._db.session_scope() as session:
                run = await runs_repo.get_run(session, run_id)
                if run is None or run.finished_at is not None:
                    return
                await runs_repo.finish_run(
                    session, run_id,
                    RefreshRunFinish(status=RefreshStatus.FAILED, errors=[RefreshError(message=message)],
                                     summary=message, finished_at=self._clock()),
                )
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not close run %s: %s", run_id, type(exc).__name__)
