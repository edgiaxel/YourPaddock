"""Models, relationships, and the constraints that protect data integrity."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.db.models import (
    Circuit,
    Claim,
    Constructor,
    ConstructorStanding,
    Driver,
    DriverStanding,
    Investigation,
    InvestigationEvidence,
    Race,
    RaceResult,
    RaceSession,
    RefreshRun,
    Season,
    Source,
    SourceItem,
    SourceItemVersion,
    Story,
    StoryItem,
)
from tests.factories import T0, make_item, make_source, make_story, n


async def assert_rejected(session, *objects, match: str | None = None):
    """Adding ``objects`` must violate a constraint. Isolated in a savepoint."""
    with pytest.raises(IntegrityError) as excinfo:
        async with session.begin_nested():
            session.add_all(objects)
            await session.flush()
    if match:
        assert match in str(excinfo.value.orig)


# --- sources and items -----------------------------------------------------------------


async def test_source_defaults_and_utc_timestamps(session):
    source = await make_source(session)
    await session.refresh(source)
    assert source.id is not None
    assert source.enabled is True
    assert source.last_error is None
    assert source.created_at.utcoffset() is not None  # timezone-aware
    assert source.created_at.astimezone(UTC) <= datetime.now(UTC)


async def test_source_slug_is_unique(session):
    source = await make_source(session)
    await assert_rejected(
        session,
        Source(slug=source.slug, name="Other", base_url="https://x.test", source_type="api", access_method="api"),
        match="uq_sources_slug",
    )


@pytest.mark.parametrize(
    "overrides, constraint",
    [
        ({"source_type": "blog"}, "ck_sources_source_type"),
        ({"access_method": "carrier-pigeon"}, "ck_sources_access_method"),
        ({"rate_limit_seconds": Decimal("-1")}, "ck_sources_rate_limit_non_negative"),
    ],
)
async def test_source_check_constraints(session, overrides, constraint):
    i = n()
    values = {
        "slug": f"s-{i}",
        "name": "S",
        "base_url": "https://x.test",
        "source_type": "api",
        "access_method": "api",
    } | overrides
    await assert_rejected(session, Source(**values), match=constraint)


async def test_duplicate_item_url_for_same_source_is_rejected(session):
    source = await make_source(session)
    item = await make_item(session, source)
    await assert_rejected(
        session,
        SourceItem(source_id=source.id, canonical_url=item.canonical_url, title="Dup", content_hash="h"),
        match="uq_source_items_source_id_canonical_url",
    )


async def test_same_url_is_allowed_for_different_sources(session):
    a, b = await make_source(session), await make_source(session)
    await make_item(session, a, canonical_url="https://shared.example.test/story")
    await make_item(session, b, canonical_url="https://shared.example.test/story")


async def test_duplicate_external_id_for_same_source_is_rejected(session):
    source = await make_source(session)
    await make_item(session, source, external_id="ext-1")
    await assert_rejected(
        session,
        SourceItem(
            source_id=source.id,
            external_id="ext-1",
            canonical_url="https://source.example.test/different-url",
            title="Same id, new URL",
            content_hash="h",
        ),
        match="uq_source_items_source_id_external_id",
    )


async def test_missing_external_ids_never_collide(session):
    source = await make_source(session)
    await make_item(session, source, external_id=None)
    await make_item(session, source, external_id=None)  # NULLs are not duplicates


async def test_same_external_id_is_allowed_for_different_sources(session):
    a, b = await make_source(session), await make_source(session)
    await make_item(session, a, external_id="ext-1")
    await make_item(session, b, external_id="ext-1")


@pytest.mark.parametrize(
    "overrides, constraint",
    [
        ({"title": "   "}, "ck_source_items_title_not_blank"),
        ({"canonical_url": ""}, "ck_source_items_canonical_url_not_blank"),
        ({"content_hash": ""}, "ck_source_items_content_hash_not_blank"),
    ],
)
async def test_source_item_blank_values_are_rejected(session, overrides, constraint):
    source = await make_source(session)
    values = {
        "source_id": source.id,
        "canonical_url": f"https://x.test/{n()}",
        "title": "T",
        "content_hash": "h",
    } | overrides
    await assert_rejected(session, SourceItem(**values), match=constraint)


async def test_source_item_requires_an_existing_source(session):
    from uuid import uuid4

    await assert_rejected(
        session,
        SourceItem(source_id=uuid4(), canonical_url="https://x.test/a", title="T", content_hash="h"),
        match="fk_source_items_source_id_sources",
    )


async def test_source_with_items_cannot_be_deleted(session):
    """Provenance must survive: deleting a source with items is blocked (RESTRICT)."""
    source = await make_source(session)
    await make_item(session, source)
    await session.commit()
    with pytest.raises(IntegrityError):
        await session.delete(source)
        await session.flush()
    await session.rollback()


async def test_item_jsonb_metadata_defaults_and_roundtrips(session):
    source = await make_source(session)
    item = await make_item(session, source, raw_metadata={"tags": ["technical"], "nested": {"k": 1}})
    plain = await make_item(session, source)
    await session.commit()
    await session.refresh(item)
    await session.refresh(plain)
    assert item.raw_metadata == {"tags": ["technical"], "nested": {"k": 1}}
    assert plain.raw_metadata == {}


async def test_item_versions_are_unique_per_content_hash(session):
    source = await make_source(session)
    item = await make_item(session, source)
    session.add(SourceItemVersion(source_item_id=item.id, content_hash="a"))
    await session.flush()
    session.add(SourceItemVersion(source_item_id=item.id, content_hash="b"))  # different hash is fine
    await session.flush()
    await assert_rejected(
        session, SourceItemVersion(source_item_id=item.id, content_hash="a"),
        match="uq_source_item_versions_source_item_id_content_hash",
    )


async def test_item_relationships_and_cascade_to_versions(session):
    source = await make_source(session)
    item = await make_item(session, source)
    session.add(SourceItemVersion(source_item_id=item.id, content_hash="a", version_metadata={"k": "v"}))
    await session.commit()

    loaded = (
        await session.scalars(
            select(Source).where(Source.id == source.id).options(selectinload(Source.items).selectinload(SourceItem.versions))
        )
    ).one()
    assert [i.id for i in loaded.items] == [item.id]
    assert loaded.items[0].versions[0].version_metadata == {"k": "v"}

    await session.delete(loaded.items[0])
    await session.commit()
    assert (await session.scalars(select(SourceItemVersion))).all() == []


# --- stories and claims ----------------------------------------------------------------


async def test_story_defaults_and_unique_slug(session):
    story = await make_story(session, slug="mclaren-pace")
    await session.refresh(story)
    assert story.status == "developing"
    assert story.importance == 3
    assert story.last_updated_at.utcoffset() is not None
    await assert_rejected(session, Story(slug="mclaren-pace", title="x", category="other"), match="uq_stories_slug")


@pytest.mark.parametrize(
    "overrides, constraint",
    [
        ({"importance": 0}, "ck_stories_importance_range"),
        ({"importance": 6}, "ck_stories_importance_range"),
        ({"category": "gossip"}, "ck_stories_category"),
        ({"status": "viral"}, "ck_stories_status"),
        ({"title": " "}, "ck_stories_title_not_blank"),
    ],
)
async def test_story_check_constraints(session, overrides, constraint):
    values = {"slug": f"s-{n()}", "title": "T", "category": "other"} | overrides
    await assert_rejected(session, Story(**values), match=constraint)


async def test_story_links_items_once_and_validates_relationship(session):
    source = await make_source(session)
    item = await make_item(session, source)
    story = await make_story(session)
    session.add(StoryItem(story_id=story.id, source_item_id=item.id))
    await session.flush()

    await assert_rejected(session, StoryItem(story_id=story.id, source_item_id=item.id), match="pk_story_items")

    other = await make_item(session, source)
    await assert_rejected(
        session,
        StoryItem(story_id=story.id, source_item_id=other.id, relationship_type="mentions"),
        match="ck_story_items_relationship",
    )


async def test_story_item_default_relationship_and_cascades(session):
    source = await make_source(session)
    item = await make_item(session, source)
    story = await make_story(session)
    link = StoryItem(story_id=story.id, source_item_id=item.id)
    session.add(link)
    await session.commit()
    await session.refresh(link)
    assert link.relationship_type == "supports"

    await session.delete(story)  # deleting a story removes links, never the evidence items
    await session.commit()
    assert (await session.scalars(select(StoryItem))).all() == []
    assert await session.get(SourceItem, item.id) is not None


async def test_claim_is_unique_per_item_and_text_hash(session):
    source = await make_source(session)
    item = await make_item(session, source)
    session.add(Claim(source_item_id=item.id, claim_text="Wing is new", claim_hash="h1", claim_type="fact"))
    await session.flush()
    await assert_rejected(
        session,
        Claim(source_item_id=item.id, claim_text="Wing is new", claim_hash="h1", claim_type="fact"),
        match="uq_claims_source_item_id_claim_hash",
    )


@pytest.mark.parametrize(
    "overrides, constraint",
    [
        ({"claim_type": "gospel"}, "ck_claims_claim_type"),
        ({"confidence": Decimal("1.5")}, "ck_claims_confidence_range"),
        ({"confidence": Decimal("-0.1")}, "ck_claims_confidence_range"),
        ({"claim_text": "  "}, "ck_claims_claim_text_not_blank"),
    ],
)
async def test_claim_check_constraints(session, overrides, constraint):
    source = await make_source(session)
    item = await make_item(session, source)
    values = {"source_item_id": item.id, "claim_text": "T", "claim_hash": f"h{n()}", "claim_type": "fact"} | overrides
    await assert_rejected(session, Claim(**values), match=constraint)


async def test_claim_provenance_survives_story_deletion_but_not_item_deletion(session):
    source = await make_source(session)
    item = await make_item(session, source)
    story = await make_story(session)
    claim = Claim(
        source_item_id=item.id, story_id=story.id, claim_text="c", claim_hash="h", claim_type="analysis",
        model_provider="ollama", model_name="gemma-test", prompt_version="v1", entity_refs=[{"type": "team", "name": "X"}],
    )
    session.add(claim)
    await session.commit()

    await session.delete(story)
    await session.commit()
    await session.refresh(claim)
    assert claim.story_id is None  # claim kept, link cleared
    assert (claim.model_provider, claim.model_name, claim.prompt_version) == ("ollama", "gemma-test", "v1")
    assert claim.entity_refs == [{"type": "team", "name": "X"}]

    await session.delete(item)
    await session.commit()
    assert (await session.scalars(select(Claim))).all() == []  # derived data goes with its evidence


# --- structured F1 data ----------------------------------------------------------------


async def _season_race(session, year=2026, round_number=1, **race_overrides):
    season = await session.scalar(select(Season).where(Season.year == year))
    if season is None:
        season = Season(year=year)
        session.add(season)
        await session.flush()
    race = Race(
        season_id=season.id, round_number=round_number, name=f"Test GP {round_number}",
        race_date=date(year, 3, round_number), **race_overrides,
    )
    session.add(race)
    await session.flush()
    return season, race


async def test_season_year_is_unique(session):
    session.add(Season(year=2026))
    await session.flush()
    await assert_rejected(session, Season(year=2026), match="uq_seasons_year")


async def test_race_round_and_external_id_are_unique_per_season(session):
    season, race = await _season_race(session, external_id="test-gp")
    await assert_rejected(
        session, Race(season_id=season.id, round_number=1, name="Dup round", race_date=date(2026, 4, 1)),
        match="uq_races_season_id_round_number",
    )
    await assert_rejected(
        session,
        Race(season_id=season.id, round_number=2, name="Dup ext", race_date=date(2026, 4, 1), external_id="test-gp"),
        match="uq_races_season_id_external_id",
    )
    # The same round number in another season is fine.
    await _season_race(session, year=2027, round_number=1)


async def test_race_status_and_round_checks(session):
    season, _ = await _season_race(session)
    await assert_rejected(
        session, Race(season_id=season.id, round_number=9, name="x", race_date=date(2026, 5, 1), status="maybe"),
        match="ck_races_status",
    )
    await assert_rejected(
        session, Race(season_id=season.id, round_number=0, name="x", race_date=date(2026, 5, 1)),
        match="ck_races_round_number_positive",
    )


async def test_race_sessions_are_unique_per_type_and_use_tz_aware_times(session):
    _, race = await _season_race(session)
    session.add(RaceSession(race_id=race.id, session_type="qualifying", starts_at=T0))
    await session.flush()
    await assert_rejected(session, RaceSession(race_id=race.id, session_type="qualifying", starts_at=T0), match="uq_race_sessions")
    await assert_rejected(session, RaceSession(race_id=race.id, session_type="warmup", starts_at=T0), match="ck_race_sessions_session_type")


async def test_race_results_and_relationships(session):
    season, race = await _season_race(session)
    driver = Driver(external_id="test_driver", code="TST", given_name="Test", family_name="Driver")
    team = Constructor(external_id="test_team", name="Test Team")
    session.add_all([driver, team])
    await session.flush()
    session.add_all(
        [
            RaceResult(race_id=race.id, driver_id=driver.id, constructor_id=team.id, position=1, points=Decimal("25")),
        ]
    )
    await session.commit()

    loaded = (
        await session.scalars(
            select(Race).where(Race.id == race.id).options(selectinload(Race.results).selectinload(RaceResult.driver))
        )
    ).one()
    assert loaded.results[0].driver.code == "TST"
    assert loaded.results[0].points == Decimal("25.00")

    # One result per driver per race.
    await assert_rejected(
        session, RaceResult(race_id=race.id, driver_id=driver.id, constructor_id=team.id, position=2),
        match="uq_race_results_race_id_driver_id",
    )
    await assert_rejected(
        session, RaceResult(race_id=race.id, driver_id=(await _other_driver(session)).id, constructor_id=team.id, position=0),
        match="ck_race_results_position_positive",
    )


async def _other_driver(session):
    driver = Driver(external_id=f"d{n()}", given_name="A", family_name="B")
    session.add(driver)
    await session.flush()
    return driver


async def test_driver_and_constructor_external_ids_are_unique(session):
    session.add_all([Driver(external_id="dup", given_name="A", family_name="B"), Constructor(external_id="dup", name="T")])
    await session.flush()
    await assert_rejected(session, Driver(external_id="dup", given_name="C", family_name="D"), match="uq_drivers_external_id")
    await assert_rejected(session, Constructor(external_id="dup", name="U"), match="uq_constructors_external_id")
    await assert_rejected(session, Driver(external_id="x", code="TOOLONG", given_name="C", family_name="D"), match="ck_drivers_code_length")
    await assert_rejected(session, Circuit(external_id="c", name="C", latitude=Decimal("91")), match="ck_circuits_latitude_range")


async def test_standings_are_unique_per_race_and_entrant(session):
    _, race = await _season_race(session)
    driver, team = await _other_driver(session), Constructor(external_id=f"t{n()}", name="T")
    session.add(team)
    await session.flush()
    session.add_all(
        [
            DriverStanding(race_id=race.id, driver_id=driver.id, position=1, points=Decimal("25")),
            ConstructorStanding(race_id=race.id, constructor_id=team.id, position=1, points=Decimal("25")),
        ]
    )
    await session.flush()
    await assert_rejected(session, DriverStanding(race_id=race.id, driver_id=driver.id, position=2, points=Decimal("1")), match="uq_driver_standings")
    await assert_rejected(session, ConstructorStanding(race_id=race.id, constructor_id=team.id, position=2, points=Decimal("1")), match="uq_constructor_standings")
    await assert_rejected(session, DriverStanding(race_id=race.id, driver_id=(await _other_driver(session)).id, position=1, points=Decimal("-1")), match="ck_driver_standings_points_non_negative")


async def test_structured_rows_keep_source_provenance(session):
    source = await make_source(session)
    _, race = await _season_race(session, source_id=source.id, fetched_at=T0)
    await session.commit()
    await session.refresh(race)
    assert race.source_id == source.id and race.fetched_at == T0

    await session.delete(source)  # provenance link clears; the race itself is kept
    await session.commit()
    await session.refresh(race)
    assert race.source_id is None


# --- refresh runs and investigations ---------------------------------------------------


async def test_refresh_run_defaults_and_checks(session):
    run = RefreshRun(trigger_type="manual", status="running")
    session.add(run)
    await session.commit()
    await session.refresh(run)
    assert run.errors == [] and run.items_new == 0 and run.finished_at is None
    assert run.started_at.utcoffset() is not None

    await assert_rejected(session, RefreshRun(trigger_type="cosmic", status="running"), match="ck_refresh_runs_trigger_type")
    await assert_rejected(session, RefreshRun(trigger_type="manual", status="halfway"), match="ck_refresh_runs_status")
    await assert_rejected(session, RefreshRun(trigger_type="manual", status="running", items_new=-1), match="ck_refresh_runs_counts_non_negative")


async def test_finished_runs_need_a_finish_time_after_start(session):
    await assert_rejected(session, RefreshRun(trigger_type="manual", status="success"), match="terminal_status_has_finished_at")
    await assert_rejected(
        session,
        RefreshRun(trigger_type="manual", status="success", started_at=T0, finished_at=T0 - timedelta(seconds=1)),
        match="ck_refresh_runs_finished_after_started",
    )


async def test_investigation_evidence_labels_and_items_are_unique(session):
    source = await make_source(session)
    first, second = await make_item(session, source), await make_item(session, source)
    investigation = Investigation(question="Why is the team faster?")
    session.add(investigation)
    await session.flush()
    session.add(InvestigationEvidence(investigation_id=investigation.id, citation_label="S1", source_item_id=first.id, used_in_answer=True))
    await session.flush()

    await assert_rejected(  # label S1 may resolve to only one record
        session, InvestigationEvidence(investigation_id=investigation.id, citation_label="S1", source_item_id=second.id),
        match="pk_investigation_evidence",
    )
    await assert_rejected(  # an item appears once per investigation
        session, InvestigationEvidence(investigation_id=investigation.id, citation_label="S2", source_item_id=first.id),
        match="uq_investigation_evidence_investigation_id_source_item_id",
    )
    await assert_rejected(session, Investigation(question="  "), match="ck_investigations_question_not_blank")


async def test_items_cited_by_an_investigation_cannot_be_deleted(session):
    source = await make_source(session)
    item = await make_item(session, source)
    investigation = Investigation(question="q")
    session.add(investigation)
    await session.flush()
    session.add(InvestigationEvidence(investigation_id=investigation.id, citation_label="S1", source_item_id=item.id))
    await session.commit()

    with pytest.raises(IntegrityError):
        await session.delete(item)
        await session.flush()
    await session.rollback()
