"""The refresh pipeline end to end: real adapters, saved fixtures, a real (throwaway) database."""

import asyncio
import itertools
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.enums import ErrorKind, RefreshStatus, RefreshTrigger, SourceRunStatus
from app.db.models import (
    Race,
    RaceResult,
    RefreshRun,
    RefreshRunSource,
    Source,
    SourceItem,
    SourceItemVersion,
)
from app.db.repositories import refresh_runs as runs_repo
from app.db.repositories import sources as sources_repo
from app.schemas.refresh import RefreshRunRead
from app.services import refresh_service as service_module
from app.services.refresh_service import (
    RefreshAlreadyRunningError,
    RefreshService,
    RefreshTooSoonError,
    UnknownSourceError,
)
from app.sources.base import AdapterResult, FetchContext
from app.sources.http import RequestPolicy
from app.sources.registry import SourceSpec, default_specs
from tests.support import FakeWeb, StepClock, T0, fixture_bytes, make_service, make_settings

NEWS = "f1-news-rss"
JOLPICA = "jolpica-f1"


async def refresh(service: RefreshService, **kw) -> RefreshRunRead:
    run_id = await service.run(RefreshTrigger.MANUAL, **kw)
    async with service._db.sessionmaker() as session:
        return RefreshRunRead.from_run(await runs_repo.get_run_with_sources(session, run_id))


def by_slug(run: RefreshRunRead) -> dict:
    return {s.source_slug: s for s in run.sources}


async def count(database, model) -> int:
    async with database.sessionmaker() as session:
        return await session.scalar(select(func.count()).select_from(model))


async def get_source(database, slug: str) -> Source:
    async with database.sessionmaker() as session:
        return await sources_repo.get_source_by_slug(session, slug)


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


# --- first ingestion -------------------------------------------------------------------


async def test_first_refresh_ingests_news_and_structured_data_end_to_end(database, web):
    run = await refresh(make_service(database, web))

    assert run.status == RefreshStatus.SUCCESS and run.sources_attempted == 2
    assert (run.items_new, run.items_updated, run.items_skipped) == (3 + 27, 0, 0)
    assert run.finished_at is not None and run.errors == []
    sources = by_slug(run)
    assert sources[NEWS].status == SourceRunStatus.SUCCESS and sources[NEWS].items_new == 3
    assert sources[JOLPICA].status == SourceRunStatus.SUCCESS and sources[JOLPICA].items_new == 27
    assert sources[JOLPICA].requests_made == 4 and sources[NEWS].requests_made == 1

    assert await count(database, SourceItem) == 3 and await count(database, SourceItemVersion) == 3
    assert await count(database, Race) == 3 and await count(database, RaceResult) == 8


async def test_news_items_keep_provenance_original_urls_and_never_get_invented_dates(database, web):
    await refresh(make_service(database, web))
    news = await get_source(database, NEWS)
    async with database.sessionmaker() as session:
        items = (await session.scalars(select(SourceItem).order_by(SourceItem.external_id))).all()
    assert {i.source_id for i in items} == {news.id}
    assert all(i.published_at is None for i in items)  # the feed publishes no dates
    assert all(i.first_seen_at == i.last_seen_at for i in items)  # retrieval time is its own field
    assert all(i.first_seen_at > T0 for i in items)
    assert items[0].raw_metadata["original_url"].startswith("https://www.formula1.com/en/latest/article/")
    assert items[0].canonical_url.startswith("https://www.formula1.com/")
    assert news.last_success_at is not None and news.last_error is None


async def test_structured_rows_carry_source_and_fetch_time(database, web):
    await refresh(make_service(database, web))
    jolpica = await get_source(database, JOLPICA)
    async with database.sessionmaker() as session:
        races = (await session.scalars(select(Race))).all()
    assert {r.source_id for r in races} == {jolpica.id} and all(r.fetched_at is not None for r in races)


async def test_the_source_registry_is_recorded_with_terms_and_attribution(database, web):
    await refresh(make_service(database, web))
    news, jolpica = await get_source(database, NEWS), await get_source(database, JOLPICA)
    assert news.terms_reviewed_at is not None and "Formula1.com" in news.attribution_text
    assert "CC BY-NC-SA" in jolpica.attribution_text and jolpica.terms_url.endswith("TERMS.md")


# --- repeated ingestion and edits ------------------------------------------------------


async def test_repeating_a_refresh_creates_no_duplicates_and_reports_no_changes(database, web):
    service = make_service(database, web)
    await refresh(service)
    tables = (SourceItem, SourceItemVersion, Race, RaceResult)
    before = [await count(database, t) for t in tables]

    run = await refresh(service)

    assert [await count(database, t) for t in tables] == before
    assert run.status == RefreshStatus.SUCCESS
    assert (run.items_new, run.items_updated, run.items_skipped) == (0, 0, 30)
    assert {s.status for s in run.sources} == {SourceRunStatus.NO_CHANGES}
    assert await count(database, RefreshRun) == 2


async def test_an_edited_article_is_detected_versioned_and_not_duplicated(database, web):
    service = make_service(database, web)
    await refresh(service)
    web.feed_body = fixture_bytes("f1_news_feed_edited.xml")  # one headline edit (slug changes) + one new item

    run = await refresh(service)

    news = by_slug(run)[NEWS]
    assert news.status == SourceRunStatus.SUCCESS
    assert (news.items_new, news.items_updated, news.items_unchanged) == (1, 1, 2)
    assert by_slug(run)[JOLPICA].status == SourceRunStatus.NO_CHANGES

    async with database.sessionmaker() as session:
        edited = (await session.scalars(select(SourceItem).where(SourceItem.external_id == "2BBBBBBBBBBBBBBBBBBBBB"))).one()
        versions = (await session.scalars(
            select(SourceItemVersion).where(SourceItemVersion.source_item_id == edited.id)
            .order_by(SourceItemVersion.observed_at))).all()
    assert edited.title.endswith("(updated)") and "penalty" in edited.normalized_text
    assert "stewards-decision-on-turn-1-incident" in edited.canonical_url  # URL followed the stable id
    assert edited.first_seen_at < edited.last_seen_at
    assert len(versions) == 2 and versions[0].content_hash != versions[1].content_hash
    assert await count(database, SourceItem) == 4


async def test_reverting_an_edit_is_not_treated_as_brand_new_content(database, web):
    service = make_service(database, web)
    await refresh(service)
    original = web.feed_body
    web.feed_body = fixture_bytes("f1_news_feed_edited.xml")
    await refresh(service)
    web.feed_body = original
    await refresh(service)
    assert await count(database, SourceItemVersion) == 5  # 3 originals + 1 edit + 1 new item; no 6th


async def test_changed_structured_results_are_reported_as_updates(database, web):
    service = make_service(database, web)
    await refresh(service)
    rows = web.jolpica.results["MRData"]["RaceTable"]["Races"][0]["Results"]
    rows[0]["status"] = "Disqualified"
    run = await refresh(service)
    assert by_slug(run)[JOLPICA].items_updated == 1 and by_slug(run)[JOLPICA].status == SourceRunStatus.SUCCESS


# --- empty vs failed vs partial --------------------------------------------------------


async def test_an_empty_feed_is_a_successful_check_distinct_from_no_changes_and_failure(database, web):
    web.feed_body = b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title></channel></rss>'
    run = await refresh(make_service(database, web))
    news = by_slug(run)[NEWS]
    assert news.status == SourceRunStatus.EMPTY and news.error_message is None and news.items_discovered == 0
    assert run.status == RefreshStatus.SUCCESS
    assert (await get_source(database, NEWS)).last_success_at is not None


async def test_a_failed_source_is_recorded_not_mistaken_for_no_news(database, web):
    service = make_service(database, web)
    first = await refresh(service)
    items_before = await count(database, SourceItem)
    web.feed_status = 503

    run = await refresh(service)

    news = by_slug(run)[NEWS]
    assert news.status == SourceRunStatus.FAILED and news.status != SourceRunStatus.NO_CHANGES
    assert news.error_kind == ErrorKind.HTTP_STATUS and "503" in news.error_message
    assert news.requests_made == 3 and web.feed_requests == 1 + 3  # bounded retries
    assert by_slug(run)[JOLPICA].status == SourceRunStatus.NO_CHANGES
    assert run.status == RefreshStatus.PARTIAL_SUCCESS
    assert [(e.source_slug, "503" in e.message) for e in run.errors] == [(NEWS, True)]
    assert await count(database, SourceItem) == items_before  # nothing lost or altered

    source = await get_source(database, NEWS)
    assert source.last_error and "503" in source.last_error
    first_success = next(s for s in first.sources if s.source_slug == NEWS).finished_at
    assert source.last_success_at == first_success  # staleness stays visible


async def test_when_every_source_fails_the_run_is_failed(database, web):
    web.feed_status = 500
    web.editorial_status = 500
    web.jolpica.fail["schedule"] = 503
    run = await refresh(make_service(database, web))
    assert run.status == RefreshStatus.FAILED
    assert {s.status for s in run.sources} == {SourceRunStatus.FAILED}
    assert {NEWS, JOLPICA} <= {e.source_slug for e in run.errors}
    assert await count(database, SourceItem) == 0 and await count(database, Race) == 0
    assert run.items_new == 0 and "failed" in run.summary.lower()


async def test_recovery_after_failure_clears_the_error_and_ingests(database, web):
    service = make_service(database, web)
    web.feed_status = 503
    assert (await refresh(service)).status == RefreshStatus.PARTIAL_SUCCESS
    web.feed_status = 200
    run = await refresh(service)
    assert run.status == RefreshStatus.SUCCESS and by_slug(run)[NEWS].items_new == 3
    assert (await get_source(database, NEWS)).last_error is None


async def test_a_component_failure_is_a_partial_failure_and_keeps_the_rest(database, web):
    web.jolpica.fail["results"] = 500
    run = await refresh(make_service(database, web))
    jolpica = by_slug(run)[JOLPICA]
    assert jolpica.status == SourceRunStatus.PARTIAL and jolpica.error_kind == ErrorKind.HTTP_STATUS
    assert jolpica.error_message.startswith("results:")
    assert run.status == RefreshStatus.PARTIAL_SUCCESS
    assert await count(database, Race) == 3 and await count(database, RaceResult) == 0
    source = await get_source(database, JOLPICA)
    assert source.last_success_at is None and source.last_error  # partial is not a success


async def test_a_failed_results_fetch_never_downgrades_previously_completed_races(database, web):
    service = make_service(database, web)
    await refresh(service)
    web.jolpica.fail["results"] = 500
    await refresh(service)
    async with database.sessionmaker() as session:
        statuses = (await session.scalars(select(Race.status).order_by(Race.round_number))).all()
    assert statuses == ["completed", "completed", "scheduled"] and await count(database, RaceResult) == 8


async def test_malformed_items_make_the_check_partial_but_valid_items_are_stored(database, web):
    web.feed_body = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
                     b"<item><title>Good</title><link>https://www.formula1.com/en/latest/article/g.1GGGGGGGGGGGG</link></item>"
                     b"<item><title>No link</title></item>"
                     b"<item><link>https://www.formula1.com/en/latest/article/x.1XXXXXXXXXXXX</link></item>"
                     b"</channel></rss>")
    run = await refresh(make_service(database, web))
    news = by_slug(run)[NEWS]
    assert news.status == SourceRunStatus.PARTIAL and news.items_invalid == 2 and news.items_new == 1
    assert "2 record(s) were malformed" in news.error_message
    assert await count(database, SourceItem) == 1 and run.status == RefreshStatus.PARTIAL_SUCCESS


async def test_a_feed_that_is_not_xml_fails_the_source_without_touching_stored_items(database, web):
    service = make_service(database, web)
    await refresh(service)
    web.feed_body = b"<html><body>Please enable JavaScript to continue</body></html>"
    run = await refresh(service)
    assert by_slug(run)[NEWS].status == SourceRunStatus.FAILED and by_slug(run)[NEWS].error_kind == ErrorKind.PARSE
    assert await count(database, SourceItem) == 3


async def test_a_refusal_is_recorded_as_blocked_and_never_retried(database, web):
    web.feed_status = 403
    run = await refresh(make_service(database, web))
    news = by_slug(run)[NEWS]
    assert news.error_kind == ErrorKind.BLOCKED and news.requests_made == 1 and web.feed_requests == 1


# --- isolation of failures --------------------------------------------------------------


async def test_a_storage_failure_rolls_back_that_source_only_and_is_recorded(database, web, monkeypatch):
    real = service_module.f1_data.persist_snapshot

    async def write_then_explode(*args, **kwargs):
        await real(*args, **kwargs)
        raise IntegrityError("INSERT ...", {}, Exception("secret-host-detail"))

    monkeypatch.setattr(service_module.f1_data, "persist_snapshot", write_then_explode)
    run = await refresh(make_service(database, web))

    jolpica = by_slug(run)[JOLPICA]
    assert jolpica.status == SourceRunStatus.FAILED and jolpica.error_kind == ErrorKind.DATABASE
    assert "secret-host-detail" not in jolpica.error_message
    assert await count(database, Race) == 0 and await count(database, RaceResult) == 0  # fully rolled back
    assert by_slug(run)[NEWS].status == SourceRunStatus.SUCCESS and await count(database, SourceItem) == 3
    assert run.status == RefreshStatus.PARTIAL_SUCCESS


class _CrashingAdapter:
    slug = "crashy"

    async def fetch(self, ctx: FetchContext) -> AdapterResult:
        raise RuntimeError("token=abc123 leaked from library")


class _HangingAdapter:
    slug = "hangy"

    async def fetch(self, ctx: FetchContext) -> AdapterResult:
        await asyncio.sleep(30)
        return AdapterResult()


def _extra_spec(settings: Settings, adapter_cls) -> SourceSpec:
    base = default_specs(settings)[0]
    registry = base.registry.model_copy(update={"slug": adapter_cls.slug, "name": adapter_cls.slug})
    return SourceSpec(registry, RequestPolicy(frozenset({"www.formula1.com"}), 0.0, 5), lambda http: adapter_cls())


async def test_an_adapter_crash_is_contained_and_its_message_is_generic(database, web):
    settings = make_settings()
    specs = default_specs(settings) + [_extra_spec(settings, _CrashingAdapter)]
    run = await refresh(make_service(database, web, settings=settings, specs=specs))
    crashy = by_slug(run)["crashy"]
    assert crashy.status == SourceRunStatus.FAILED and crashy.error_kind == ErrorKind.INTERNAL
    assert "abc123" not in crashy.error_message and "leaked" not in crashy.error_message
    assert by_slug(run)[NEWS].status == SourceRunStatus.SUCCESS and run.status == RefreshStatus.PARTIAL_SUCCESS


async def test_a_hanging_source_is_cut_off_by_the_run_time_limit(database, web):
    settings = make_settings(refresh_run_timeout_seconds=0.3)
    specs = default_specs(settings) + [_extra_spec(settings, _HangingAdapter)]
    run = await refresh(make_service(database, web, settings=settings, specs=specs))
    hangy = by_slug(run)["hangy"]
    assert hangy.status == SourceRunStatus.FAILED and hangy.error_kind == ErrorKind.TIMEOUT
    assert by_slug(run)[NEWS].status == SourceRunStatus.SUCCESS


async def test_an_unexpected_pipeline_error_still_closes_the_run_as_failed(database, web, monkeypatch):
    service = make_service(database, web)

    async def boom(self, run_id, slugs):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(RefreshService, "_execute", boom)
    run_id = await service.start(RefreshTrigger.MANUAL)
    await service.execute(run_id)  # must not raise
    async with database.sessionmaker() as session:
        run = await runs_repo.get_run(session, run_id)
    assert run.status == "failed" and run.finished_at is not None and "kaboom" not in str(run.errors)


# --- selection, concurrency, cooldown ---------------------------------------------------


async def test_disabled_sources_are_skipped_and_all_disabled_is_a_failure_not_success(database, web):
    service = make_service(database, web)
    await refresh(service)
    async with database.session_scope() as session:
        for slug in service._specs:
            await sources_repo.upsert_source(session, (await _registry(slug, service)), update_enabled=True)
    run = await refresh(service)
    assert run.sources_attempted == 0 and run.status == RefreshStatus.FAILED
    assert run.errors[0].message == "No enabled sources to refresh."

    async with database.session_scope() as session:
        await sources_repo.upsert_source(session, (await _registry(NEWS, service, enabled=True)))
    run = await refresh(service)
    assert [s.source_slug for s in run.sources] == [NEWS] and "Skipped disabled: jolpica-f1" in run.summary


async def _registry(slug: str, service: RefreshService, enabled: bool = False):
    return service._specs[slug].registry.model_copy(update={"enabled": enabled})


async def test_re_syncing_the_registry_does_not_re_enable_a_disabled_source(database, web):
    service = make_service(database, web)
    await refresh(service)
    async with database.session_scope() as session:
        await sources_repo.upsert_source(session, await _registry(JOLPICA, service))  # disable
    await refresh(service)  # start() re-syncs the registry
    assert (await get_source(database, JOLPICA)).enabled is False


async def test_targeted_refresh_touches_only_the_requested_source(database, web):
    run = await refresh(make_service(database, web), source_slugs=[JOLPICA])
    assert [s.source_slug for s in run.sources] == [JOLPICA] and web.feed_requests == 0
    assert await count(database, SourceItem) == 0 and await count(database, Race) == 3


async def test_unknown_source_slugs_are_rejected_before_a_run_is_created(database, web):
    service = make_service(database, web)
    with pytest.raises(UnknownSourceError):
        service.validate_slugs(["nope"])
    service.validate_slugs(None)
    service.validate_slugs([NEWS])


async def test_a_second_refresh_cannot_start_while_one_is_running(database, web):
    service = make_service(database, web)
    run_id = await service.start(RefreshTrigger.MANUAL)
    with pytest.raises(RefreshAlreadyRunningError) as excinfo:
        await service.start(RefreshTrigger.SCHEDULED)
    assert excinfo.value.run_id == run_id
    await service.execute(run_id)
    await service.start(RefreshTrigger.SCHEDULED)  # fine once the first is finished


async def test_simultaneous_starts_create_exactly_one_run(database, web):
    service = make_service(database, web)
    results = await asyncio.gather(*(service.start(RefreshTrigger.MANUAL) for _ in range(5)), return_exceptions=True)
    assert sum(isinstance(r, RefreshAlreadyRunningError) for r in results) == 4
    assert await count(database, RefreshRun) == 1


async def test_dead_runs_are_closed_and_do_not_block_new_refreshes(database, web):
    service = make_service(database, web)
    async with database.session_scope() as session:
        stale = await runs_repo.start_run(session, RefreshTrigger.SCHEDULED, started_at=T0 - timedelta(hours=3))
    run = await refresh(service)
    assert run.status == RefreshStatus.SUCCESS
    async with database.sessionmaker() as session:
        closed = await runs_repo.get_run(session, stale.id)
    assert closed.status == "failed" and "did not finish" in closed.errors[0]["message"]


async def test_manual_cooldown_protects_upstream_but_scheduled_runs_are_not_limited(database, web):
    service = make_service(database, web, settings=make_settings(refresh_manual_cooldown_seconds=600))
    await refresh(service)
    with pytest.raises(RefreshTooSoonError) as excinfo:
        await service.start(RefreshTrigger.MANUAL, enforce_cooldown=True)
    assert 0 < excinfo.value.retry_after_seconds <= 601
    await service.start(RefreshTrigger.SCHEDULED)  # the scheduler decides its own cadence


async def test_run_counts_aggregate_the_per_source_rows(database, web):
    run = await refresh(make_service(database, web))
    assert run.items_discovered == sum(s.items_discovered for s in run.sources) == 30
    async with database.sessionmaker() as session:
        rows = (await session.scalars(select(RefreshRunSource))).all()
    assert len(rows) == 2 and all(r.finished_at >= r.started_at for r in rows)
