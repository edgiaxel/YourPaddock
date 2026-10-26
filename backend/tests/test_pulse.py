"""Paddock Pulse: fingerprint, citation checks, and saved briefings."""

import json

import pytest

from app.ai.briefing import EvidenceItem, EvidenceStory, RaceContext, validate_pulse
from app.ai.base import LLMError
from app.db.enums import RefreshTrigger
from app.services.pulse_service import describe_pulse, fingerprint, generate_if_needed, load_evidence
from tests.support import FakeLLM, FakeWeb, make_service, make_settings

STORY = EvidenceStory(
    story_id="story-1",
    title="Red Bull names two focus areas",
    category="technical",
    importance=4,
    updated_at="2026-10-24T15:10:00+00:00",
    items=[EvidenceItem(id="item-1", title="Austin practice", excerpt="Verstappen finished second.", content_hash="abc")],
)
RACE = RaceContext(marker="2026:race:none", season=2026, race_name="United States Grand Prix")


def _draft(story_id: str, item_id: str) -> dict:
    return {
        "headline": "Austin practice left the order tight",
        "developments": [{
            "title": "Verstappen close to the front",
            "reported": "The article says he finished second and third in practice.",
            "why_it_matters": "That could mean the car is in the fight, not that a named part caused it.",
            "story_id": story_id,
            "source_item_ids": [item_id],
            "confidence": "medium",
            "status": "reported",
        }],
        "open_questions": ["The two focus areas are not named."],
        "watch_items": ["Qualifying"],
    }


def test_fingerprint_ignores_wording_and_tracks_content():
    assert fingerprint([STORY], RACE, model="gemma3:4b") == fingerprint([STORY], RACE, model="gemma3:4b")
    changed = STORY.model_copy(update={"items": [STORY.items[0].model_copy(update={"content_hash": "def"})]})
    assert fingerprint([STORY], RACE, model="gemma3:4b") != fingerprint([changed], RACE, model="gemma3:4b")


def test_unknown_story_id_is_rejected():
    with pytest.raises(ValueError):
        validate_pulse(json.dumps(_draft("missing", "item-1")), [STORY])


def test_a_known_story_is_kept_when_another_citation_is_unknown():
    raw = _draft("story-1", "item-1")
    raw["developments"].append({**_draft("missing", "item-1")["developments"][0]})
    draft = validate_pulse(json.dumps(raw), [STORY])
    assert len(draft.developments) == 1
    assert draft.developments[0].story_id == "story-1"


def test_malformed_output_is_rejected():
    with pytest.raises(ValueError):
        validate_pulse("not-json", [STORY])


async def test_refresh_with_no_model_does_not_start_a_briefing(database):
    service = make_service(database, FakeWeb())
    await service.run(RefreshTrigger.MANUAL)
    assert service.pulse_task is None


async def test_generation_is_saved_once_and_a_failure_keeps_it(database):
    service = make_service(database, FakeWeb())
    await service.run(RefreshTrigger.MANUAL)
    settings = make_settings(llm_provider="ollama", ollama_model="fake-gemma")
    async with database.sessionmaker() as session:
        stories, _race = await load_evidence(session)
    assert stories
    story = stories[0]
    good = FakeLLM(_draft(story.story_id, story.items[0].id))
    assert await generate_if_needed(database, settings, provider=good) == "ready"
    assert await generate_if_needed(database, settings, provider=good) == "unchanged"
    assert len(good.calls) == 1

    bad = FakeLLM(LLMError("The model returned nothing usable."))
    assert await generate_if_needed(database, settings, provider=bad, force=True) == "failed"
    async with database.sessionmaker() as session:
        view = await describe_pulse(session, settings)
    assert view["headline"] == "Austin practice left the order tight"
    assert view["state"] == "failed"
    assert view["developments"][0]["story_id"] == story.story_id

    assert await generate_if_needed(database, make_settings()) == "disabled"
    async with database.sessionmaker() as session:
        still = await describe_pulse(session, make_settings())
    assert still["headline"] == view["headline"]
    assert still["model_enabled"] is False


async def test_overview_returns_the_saved_briefing_without_calling_a_model(database):
    from tests.test_news_api import api_client

    service = make_service(database, FakeWeb())
    await service.run(RefreshTrigger.MANUAL)
    settings = make_settings(llm_provider="ollama", ollama_model="fake-gemma")
    async with database.sessionmaker() as session:
        stories, _race = await load_evidence(session)
    await generate_if_needed(
        database, settings, provider=FakeLLM(_draft(stories[0].story_id, stories[0].items[0].id)),
    )
    async with api_client(database, settings=make_settings()) as client:
        body = (await client.get("/api/v1/overview")).json()
    assert body["pulse"]["state"] in {"fresh", "failed", "stale"}
    assert body["pulse"]["headline"]
    assert body["pulse"]["model_enabled"] is False
