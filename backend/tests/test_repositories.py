import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.db.enums import (
    AccessMethod,
    ClaimType,
    RefreshStatus,
    RefreshTrigger,
    SourceType,
    StoryCategory,
    StoryItemRelationship,
)
from app.db.models import Claim, SourceItem, SourceItemVersion
from app.db.repositories import claims as claims_repo
from app.db.repositories import refresh_runs as runs_repo
from app.db.repositories import source_items as items_repo
from app.db.repositories import sources as sources_repo
from app.db.repositories import stories as stories_repo
from app.db.repositories.source_items import ItemOutcome
from app.schemas.refresh import RefreshError, RefreshRunFinish
from app.schemas.sources import SourceItemUpsert, SourceUpsert
from app.schemas.stories import ClaimCreate, StoryCreate
from tests.factories import T0, item_upsert, make_item, make_source, make_story


async def count(session, model) -> int:
    return await session.scalar(select(func.count()).select_from(model))


# --- sources ---------------------------------------------------------------------------


def _source_data(**overrides) -> SourceUpsert:
    return SourceUpsert(
        **{
            "slug": "official-f1",
            "name": "Official F1",
            "base_url": "https://www.formula1.example.test",
            "source_type": SourceType.OFFICIAL,
            "access_method": AccessMethod.RSS,
        }
        | overrides
    )


async def test_upsert_source_is_idempotent_and_updates_registry_fields(session):
    first = await sources_repo.upsert_source(session, _source_data())
    again = await sources_repo.upsert_source(session, _source_data(name="Official F1 (renamed)", enabled=False))
    await session.commit()

    assert again.id == first.id
    assert await count(session, type(first)) == 1
    assert (again.name, again.enabled) == ("Official F1 (renamed)", False)


async def test_reseeding_a_source_does_not_erase_health_state(session):
    source = await sources_repo.upsert_source(session, _source_data())
    await sources_repo.record_source_success(session, source.id, at=T0)
    await sources_repo.record_source_failure(session, source.id, "HTTP 503 from feed", at=T0 + timedelta(hours=1))
    await sources_repo.upsert_source(session, _source_data(name="Renamed"))
    await session.commit()
    session.expire_all()

    reloaded = await sources_repo.get_source_by_slug(session, "official-f1")
    assert reloaded.last_success_at == T0  # staleness stays visible after a failure
    assert reloaded.last_attempt_at == T0 + timedelta(hours=1)
    assert reloaded.last_error == "HTTP 503 from feed"


async def test_success_clears_last_error_and_long_errors_are_truncated(session):
    source = await sources_repo.upsert_source(session, _source_data())
    await sources_repo.record_source_failure(session, source.id, "x" * 5000)
    await session.refresh(source)
    assert len(source.last_error) == sources_repo.MAX_ERROR_LENGTH
    await sources_repo.record_source_success(session, source.id)
    await session.refresh(source)
    assert source.last_error is None and source.last_success_at is not None


async def test_list_sources_empty_and_enabled_filter(session):
    assert await sources_repo.list_sources(session) == []
    await sources_repo.upsert_source(session, _source_data())
    await sources_repo.upsert_source(session, _source_data(slug="disabled", name="Disabled", enabled=False))
    assert [s.slug for s in await sources_repo.list_sources(session, enabled_only=True)] == ["official-f1"]
    assert len(await sources_repo.list_sources(session)) == 2


def test_source_upsert_validates_slug_and_url():
    with pytest.raises(ValidationError):
        _source_data(slug="Has Spaces")
    with pytest.raises(ValidationError):
        _source_data(base_url="not-a-url")
    with pytest.raises(ValidationError):
        _source_data(rate_limit_seconds=-1)


# --- source items: idempotency and change detection ------------------------------------


async def test_first_observation_creates_item_and_first_version(session):
    source = await make_source(session)
    result = await items_repo.upsert_observed_item(session, item_upsert(source.id))

    assert result.outcome == ItemOutcome.NEW and result.version_created
    assert result.item.first_seen_at == result.item.last_seen_at == T0
    assert result.version.content_hash == "hash-v1"
    assert await count(session, SourceItem) == 1 and await count(session, SourceItemVersion) == 1


async def test_second_identical_refresh_creates_no_duplicates_and_no_new_version(session):
    source = await make_source(session)
    await items_repo.upsert_observed_item(session, item_upsert(source.id))
    again = await items_repo.upsert_observed_item(
        session, item_upsert(source.id, observed_at=T0 + timedelta(hours=6))
    )
    await session.commit()

    assert again.outcome == ItemOutcome.UNCHANGED and not again.version_created
    assert again.item.first_seen_at == T0
    assert again.item.last_seen_at == T0 + timedelta(hours=6)
    assert await count(session, SourceItem) == 1 and await count(session, SourceItemVersion) == 1


async def test_changed_content_records_a_new_version(session):
    source = await make_source(session)
    first = await items_repo.upsert_observed_item(session, item_upsert(source.id))
    changed = await items_repo.upsert_observed_item(
        session,
        item_upsert(source.id, content_hash="hash-v2", title="Front wing update (revised)",
                    normalized_text="New excerpt", observed_at=T0 + timedelta(days=1)),
    )
    await session.commit()

    assert changed.outcome == ItemOutcome.UPDATED and changed.version_created
    assert changed.item.id == first.item.id
    assert changed.item.title == "Front wing update (revised)"
    assert changed.item.content_hash == "hash-v2"
    assert changed.item.first_seen_at == T0
    assert changed.version.id != first.version.id
    assert await count(session, SourceItem) == 1 and await count(session, SourceItemVersion) == 2


async def test_reverting_to_known_content_does_not_look_like_new_content(session):
    """A -> B -> A: extraction keyed on `version_created` must not run again for A."""
    source = await make_source(session)
    await items_repo.upsert_observed_item(session, item_upsert(source.id, content_hash="A"))
    await items_repo.upsert_observed_item(session, item_upsert(source.id, content_hash="B", observed_at=T0 + timedelta(hours=1)))
    back = await items_repo.upsert_observed_item(session, item_upsert(source.id, content_hash="A", observed_at=T0 + timedelta(hours=2)))

    assert back.outcome == ItemOutcome.UPDATED and not back.version_created
    assert back.item.content_hash == "A"
    assert await count(session, SourceItemVersion) == 2
    latest = await items_repo.get_latest_version(session, back.item.id)
    assert latest.content_hash == "A"


async def test_missing_optional_fields_do_not_erase_known_values(session):
    source = await make_source(session)
    await items_repo.upsert_observed_item(
        session, item_upsert(source.id, author="A. Writer", published_at=T0, item_type="technical", language="en")
    )
    updated = await items_repo.upsert_observed_item(session, item_upsert(source.id, content_hash="hash-v2"))
    assert (updated.item.author, updated.item.published_at, updated.item.item_type, updated.item.language) == (
        "A. Writer", T0, "technical", "en",
    )


async def test_external_id_matches_item_even_when_its_url_changes(session):
    source = await make_source(session)
    first = await items_repo.upsert_observed_item(
        session, item_upsert(source.id, external_id="ext-9", canonical_url="https://source.example.test/old")
    )
    moved = await items_repo.upsert_observed_item(
        session, item_upsert(source.id, external_id="ext-9", canonical_url="https://source.example.test/new")
    )
    await session.commit()

    assert moved.item.id == first.item.id
    assert moved.item.canonical_url == "https://source.example.test/new"
    assert moved.outcome == ItemOutcome.UNCHANGED
    assert await count(session, SourceItem) == 1


async def test_external_id_is_backfilled_on_items_first_seen_without_one(session):
    source = await make_source(session)
    await items_repo.upsert_observed_item(session, item_upsert(source.id))
    later = await items_repo.upsert_observed_item(session, item_upsert(source.id, external_id="ext-1"))
    assert later.item.external_id == "ext-1" and await count(session, SourceItem) == 1


async def test_same_url_in_two_sources_stays_two_items(session):
    a, b = await make_source(session), await make_source(session)
    await items_repo.upsert_observed_item(session, item_upsert(a.id))
    await items_repo.upsert_observed_item(session, item_upsert(b.id))
    assert await count(session, SourceItem) == 2


async def test_concurrent_refreshes_converge_on_one_item_and_one_version(database):
    async with database.session_scope() as setup:
        source = await make_source(setup)

    async def refresh() -> ItemOutcome:
        async with database.session_scope() as s:
            result = await items_repo.upsert_observed_item(s, item_upsert(source.id, external_id="race-1"))
            return result.outcome

    outcomes = await asyncio.gather(*(refresh() for _ in range(6)))

    assert sorted(outcomes).count(ItemOutcome.NEW) == 1  # exactly one winner created it
    assert set(outcomes) <= {ItemOutcome.NEW, ItemOutcome.UNCHANGED}
    async with database.sessionmaker() as s:
        assert await count(s, SourceItem) == 1
        assert await count(s, SourceItemVersion) == 1


def test_item_upsert_rejects_naive_datetimes_and_bad_input():
    source_id = uuid4()
    with pytest.raises(ValidationError):
        SourceItemUpsert(source_id=source_id, canonical_url="https://x.test/a", title="T", content_hash="h",
                         published_at=datetime(2026, 1, 1))  # naive
    with pytest.raises(ValidationError):
        SourceItemUpsert(source_id=source_id, canonical_url="ftp://x.test/a", title="T", content_hash="h")
    with pytest.raises(ValidationError):
        SourceItemUpsert(source_id=source_id, canonical_url="https://x.test/a", title="  ", content_hash="h")
    with pytest.raises(ValidationError):
        SourceItemUpsert(source_id=source_id, canonical_url="https://x.test/a", title="T", content_hash="")


def test_item_upsert_normalises_datetimes_to_utc():
    from datetime import timezone

    plus7 = timezone(timedelta(hours=7))
    item = item_upsert(uuid4(), published_at=datetime(2026, 3, 1, 19, 0, tzinfo=plus7))
    assert item.published_at == datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    assert item.published_at.utcoffset() == timedelta(0)


# --- stories ---------------------------------------------------------------------------


async def test_create_story_and_duplicate_slug(session):
    story = await stories_repo.create_story(
        session, StoryCreate(slug="front-wing", title="Front wing", category=StoryCategory.TECHNICAL)
    )
    assert story.status == "developing" and story.importance == 3 and story.last_updated_at is not None
    assert (await stories_repo.get_story_by_slug(session, "front-wing")).id == story.id
    assert await stories_repo.get_story_by_slug(session, "nope") is None
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await stories_repo.create_story(
                session, StoryCreate(slug="front-wing", title="Dup", category=StoryCategory.OTHER)
            )


async def test_ai_summary_provenance_is_stored_separately_from_published_data(session):
    story = await stories_repo.create_story(
        session,
        StoryCreate(slug="s", title="T", category=StoryCategory.OTHER, summary="Model summary",
                    summary_model_provider="ollama", summary_model_name="gemma-test", summary_prompt_version="v1"),
    )
    assert story.summary_model_provider == "ollama" and story.summary == "Model summary"
    plain = await make_story(session)
    assert plain.summary_model_provider is None  # not model-generated


async def test_link_item_is_idempotent_and_updates_relationship(session):
    source = await make_source(session)
    item, story = await make_item(session, source), await make_story(session)

    assert await stories_repo.link_item(session, story.id, item.id) is True
    assert await stories_repo.link_item(session, story.id, item.id) is False
    assert await stories_repo.link_item(session, story.id, item.id, StoryItemRelationship.CONTRADICTS) is False
    links = await stories_repo.get_story_timeline(session, story.id)
    assert len(links) == 1 and links[0].relationship_type == "contradicts"


async def test_story_timeline_orders_by_published_at_with_unknown_dates_last(session):
    source = await make_source(session)
    story = await make_story(session)
    undated_early = await make_item(session, source, published_at=None, first_seen_at=T0)
    newer = await make_item(session, source, published_at=T0 + timedelta(days=2))
    older = await make_item(session, source, published_at=T0)
    undated_late = await make_item(session, source, published_at=None, first_seen_at=T0 + timedelta(days=1))
    for item in (undated_late, newer, undated_early, older):
        await stories_repo.link_item(session, story.id, item.id)

    timeline = await stories_repo.get_story_timeline(session, story.id)
    assert [link.source_item_id for link in timeline] == [older.id, newer.id, undated_early.id, undated_late.id]
    assert timeline[0].source_item.title == older.title  # items eagerly loaded


async def test_list_recent_stories_orders_and_filters(session):
    assert await stories_repo.list_recent_stories(session) == []
    old = await make_story(session, last_updated_at=T0, importance=5)
    new = await make_story(session, last_updated_at=T0 + timedelta(days=1), importance=2)
    assert [s.id for s in await stories_repo.list_recent_stories(session)] == [new.id, old.id]
    assert [s.id for s in await stories_repo.list_recent_stories(session, min_importance=4)] == [old.id]
    assert len(await stories_repo.list_recent_stories(session, limit=1)) == 1


# --- claims ----------------------------------------------------------------------------


def _claim(item_id, text="The team introduced a new front wing.", **overrides) -> ClaimCreate:
    return ClaimCreate(
        **{"source_item_id": item_id, "claim_text": text, "claim_type": ClaimType.FACT,
           "model_provider": "ollama", "model_name": "gemma-test", "prompt_version": "extract-v1"} | overrides
    )


async def test_add_claims_is_idempotent(session):
    source = await make_source(session)
    item = await make_item(session, source)

    first = await claims_repo.add_claims(session, [_claim(item.id), _claim(item.id, "Pace is up.", claim_type=ClaimType.ANALYSIS)])
    second = await claims_repo.add_claims(session, [_claim(item.id), _claim(item.id, "Pace is up.", claim_type=ClaimType.ANALYSIS)])

    assert (first.inserted, first.skipped) == (2, 0)
    assert (second.inserted, second.skipped) == (0, 2)
    stored = await claims_repo.list_claims_for_item(session, item.id)
    # Same transaction => same created_at, so only compare content, not row order.
    assert sorted(c.claim_type for c in stored) == ["analysis", "fact"]
    assert all(c.model_name == "gemma-test" and c.prompt_version == "extract-v1" for c in stored)


async def test_claim_dedup_ignores_case_and_whitespace_and_duplicates_within_a_batch(session):
    source = await make_source(session)
    item = await make_item(session, source)
    result = await claims_repo.add_claims(
        session, [_claim(item.id, "Wing  is new"), _claim(item.id, "  wing is NEW "), _claim(item.id, "Different claim")]
    )
    assert (result.inserted, result.skipped) == (2, 1)
    assert claims_repo.compute_claim_hash("Wing  is new") == claims_repo.compute_claim_hash(" wing IS new")


async def test_same_claim_on_different_items_is_kept_separately(session):
    source = await make_source(session)
    a, b = await make_item(session, source), await make_item(session, source)
    result = await claims_repo.add_claims(session, [_claim(a.id), _claim(b.id)])
    assert result.inserted == 2


async def test_add_no_claims_is_a_noop_and_story_claims_are_listed(session):
    assert (await claims_repo.add_claims(session, [])).inserted == 0
    source = await make_source(session)
    item, story = await make_item(session, source), await make_story(session)
    await claims_repo.add_claims(session, [_claim(item.id, story_id=story.id, confidence=Decimal("0.8"))])
    claims = await claims_repo.list_claims_for_story(session, story.id)
    assert len(claims) == 1 and claims[0].confidence == Decimal("0.800")
    assert await claims_repo.list_claims_for_story(session, (await make_story(session)).id) == []


def test_claim_create_validates_enum_and_confidence_range():
    item_id = uuid4()
    with pytest.raises(ValidationError):
        ClaimCreate(source_item_id=item_id, claim_text="x", claim_type="gospel")
    with pytest.raises(ValidationError):
        ClaimCreate(source_item_id=item_id, claim_text="x", claim_type="fact", confidence=1.2)
    with pytest.raises(ValidationError):
        ClaimCreate(source_item_id=item_id, claim_text=" ", claim_type="fact")


async def test_claims_can_reference_the_version_they_were_extracted_from(session):
    source = await make_source(session)
    result = await items_repo.upsert_observed_item(session, item_upsert(source.id))
    await claims_repo.add_claims(
        session, [_claim(result.item.id, source_item_version_id=result.version.id)]
    )
    (claim,) = (await session.scalars(select(Claim))).all()
    assert claim.source_item_version_id == result.version.id


# --- refresh runs ----------------------------------------------------------------------


async def test_refresh_run_lifecycle_success(session):
    run = await runs_repo.start_run(session, RefreshTrigger.MANUAL, started_at=T0)
    assert run.status == RefreshStatus.RUNNING and run.finished_at is None

    done = await runs_repo.finish_run(
        session, run.id,
        RefreshRunFinish(status=RefreshStatus.SUCCESS, sources_attempted=3, items_discovered=10,
                         items_new=4, items_updated=1, items_skipped=5, finished_at=T0 + timedelta(seconds=9)),
    )
    assert (done.status, done.items_new, done.items_skipped) == ("success", 4, 5)
    assert done.finished_at == T0 + timedelta(seconds=9)
    assert (await runs_repo.get_run(session, run.id)).id == run.id


async def test_partial_failure_is_recorded_with_safe_per_source_errors(session):
    run = await runs_repo.start_run(session, RefreshTrigger.SCHEDULED)
    done = await runs_repo.finish_run(
        session, run.id,
        RefreshRunFinish(status=RefreshStatus.PARTIAL_SUCCESS, sources_attempted=2, items_discovered=3, items_new=3,
                         errors=[RefreshError(source_slug="fia", message="Timed out after 20s")]),
    )
    await session.commit()
    stored = await runs_repo.get_run(session, done.id)
    await session.refresh(stored)  # re-read from the database, not the identity map
    assert stored.status == "partial_success"
    assert stored.errors == [{"source_slug": "fia", "message": "Timed out after 20s"}]


def test_a_run_with_errors_cannot_claim_plain_success():
    with pytest.raises(ValidationError):
        RefreshRunFinish(status=RefreshStatus.SUCCESS, errors=[RefreshError(message="boom")])
    with pytest.raises(ValidationError):
        RefreshRunFinish(status=RefreshStatus.RUNNING)  # not a terminal status
    with pytest.raises(ValidationError):
        RefreshRunFinish(status=RefreshStatus.SUCCESS, items_new=-1)


async def test_finishing_a_run_twice_or_an_unknown_run_is_an_error(session):
    run = await runs_repo.start_run(session, RefreshTrigger.STARTUP)
    result = RefreshRunFinish(status=RefreshStatus.FAILED, errors=[RefreshError(message="all sources down")])
    await runs_repo.finish_run(session, run.id, result)

    with pytest.raises(runs_repo.RefreshRunAlreadyFinishedError):
        await runs_repo.finish_run(session, run.id, result)
    with pytest.raises(runs_repo.RefreshRunNotFoundError):
        await runs_repo.finish_run(session, uuid4(), result)


async def test_latest_run_is_none_when_empty_then_most_recent(session):
    assert await runs_repo.get_latest_run(session) is None
    older = await runs_repo.start_run(session, RefreshTrigger.MANUAL, started_at=T0)
    newer = await runs_repo.start_run(session, RefreshTrigger.SCHEDULED, started_at=T0 + timedelta(hours=24))
    assert (await runs_repo.get_latest_run(session)).id == newer.id != older.id
