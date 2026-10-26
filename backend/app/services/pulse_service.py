"""Select evidence, call the configured model, and store a Paddock Pulse.

Overview reads the saved row. This module is the only place that calls the model for a briefing.
"""

import hashlib
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import LLMError, LLMProvider
from app.ai.briefing import (
    MAX_STORIES,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    EvidenceItem,
    EvidenceStory,
    RaceContext,
    build_prompt,
    output_schema,
    validate_pulse,
)
from app.ai.factory import build_llm_provider
from app.core.config import Settings
from app.core.text import fold
from app.db.enums import BriefingStatus
from app.db.models import Briefing, BriefingStory, Claim, SourceItem, Story, StoryItem
from app.db.repositories import f1_data
from app.db.session import Database

logger = logging.getLogger(__name__)

LOCK_FOR = timedelta(minutes=15)
EXCERPT = 400


def fingerprint(
    stories: list[EvidenceStory],
    race: RaceContext,
    *,
    model: str,
    prefs: str = "",
) -> str:
    lines = [PROMPT_VERSION, model, prefs or "default"]
    for story in stories:
        hashes = ",".join(sorted(f"{item.id}:{item.content_hash}" for item in story.items))
        lines.append(f"{story.story_id}|{story.updated_at}|{hashes}")
    lines.append(race.marker)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def preference_key(drivers: list[str], constructors: list[str], categories: list[str]) -> str:
    def clean(values: list[str]) -> str:
        return ",".join(sorted({fold(value) for value in values if value.strip()}))

    return f"{clean(drivers)}|{clean(constructors)}|{clean(categories)}"


def _apply_preferences(stories: list[EvidenceStory], prefs: str) -> list[EvidenceStory]:
    tokens = [part for part in prefs.replace("|", ",").split(",") if part]
    if not tokens:
        return stories[:MAX_STORIES]

    def score(story: EvidenceStory) -> tuple[int, int]:
        blob = fold(" ".join([story.title, story.summary or "", story.category, *story.claims]))
        return (sum(1 for token in tokens if token in blob), story.importance)

    return sorted(stories, key=score, reverse=True)[:MAX_STORIES]


async def load_evidence(
    session: AsyncSession,
    prefs: str = "",
) -> tuple[list[EvidenceStory], RaceContext]:
    story_rows = (
        await session.execute(
            select(Story.id)
            .join(StoryItem, StoryItem.story_id == Story.id)
            .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
            .where(or_(SourceItem.item_type.is_(None), SourceItem.item_type != "document"))
            .group_by(Story.id)
            .order_by(func.max(Story.importance).desc(), func.max(Story.last_updated_at).desc())
            .limit(MAX_STORIES * 3)
        )
    ).all()
    story_ids = [row[0] for row in story_rows]
    stories: list[EvidenceStory] = []
    if story_ids:
        items = (
            await session.execute(
                select(Story, SourceItem)
                .join(StoryItem, StoryItem.story_id == Story.id)
                .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
                .where(
                    Story.id.in_(story_ids),
                    or_(SourceItem.item_type.is_(None), SourceItem.item_type != "document"),
                )
            )
        ).all()
        claims = (
            await session.scalars(select(Claim).where(Claim.story_id.in_(story_ids)))
        ).all()
        claims_by_story: dict[UUID, list[str]] = {}
        for claim in claims:
            if claim.story_id is None:
                continue
            bucket = claims_by_story.setdefault(claim.story_id, [])
            if len(bucket) < 3:
                bucket.append(claim.claim_text)
        grouped: dict[UUID, EvidenceStory] = {}
        for story, item in items:
            entry = grouped.get(story.id)
            if entry is None:
                entry = EvidenceStory(
                    story_id=str(story.id),
                    title=story.title,
                    summary=story.summary,
                    category=story.category,
                    importance=story.importance,
                    updated_at=story.last_updated_at.isoformat(),
                    items=[],
                    claims=claims_by_story.get(story.id, []),
                )
                grouped[story.id] = entry
            excerpt = (item.normalized_text or "")[:EXCERPT]
            entry.items.append(
                EvidenceItem(id=str(item.id), title=item.title, excerpt=excerpt, content_hash=item.content_hash)
            )
        order = {story_id: index for index, story_id in enumerate(story_ids)}
        stories = sorted(grouped.values(), key=lambda story: order[UUID(story.story_id)])
        stories = _apply_preferences(stories, prefs)

    seasons = await f1_data.get_available_seasons(session)
    if not seasons:
        return stories, RaceContext(marker="none")
    season = seasons[0]
    race = await f1_data.get_next_race(session, season)
    _round, _name, standings = await f1_data.get_latest_driver_standings(session, season)
    board: list[str] = []
    fetched: datetime | None = None
    for standing, _constructor in standings[:3]:
        name = f"{standing.driver.given_name} {standing.driver.family_name}"
        board.append(f"{standing.position}. {name} ({standing.points} pts)")
        if standing.fetched_at and (fetched is None or standing.fetched_at > fetched):
            fetched = standing.fetched_at
    marker = f"{season}:{race.id if race else 'none'}:{fetched.isoformat() if fetched else 'none'}"
    return stories, RaceContext(
        season=season,
        race_name=race.name if race else None,
        round_number=race.round_number if race else None,
        race_date=race.race_date.isoformat() if race and race.race_date else None,
        leaderboard=board,
        marker=marker,
    )


def _busy(row: Briefing, now: datetime) -> bool:
    started = row.generation_started_at
    return started is not None and now - started < LOCK_FOR


async def generate_if_needed(
    database: Database,
    settings: Settings,
    *,
    provider: LLMProvider | None = None,
    force: bool = False,
    drivers: list[str] | None = None,
    constructors: list[str] | None = None,
    categories: list[str] | None = None,
) -> str:
    """Generate when the evidence fingerprint is new. Returns a short status word."""
    model = provider if provider is not None else build_llm_provider(settings)
    if model is None:
        return "disabled"

    async with database.session_scope() as session:
        prefs = preference_key(drivers or [], constructors or [], categories or [])
        stories, race = await load_evidence(session, prefs)
        if not stories:
            return "empty"
        token = fingerprint(stories, race, model=model.model, prefs=prefs)
        try:
            decision, pack_prompt = await _claim(session, token, stories, race, force=force)
        except IntegrityError:
            return "busy"
    if decision != "go":
        return decision

    try:
        response = await model.generate_json(
            system=SYSTEM_PROMPT, prompt=pack_prompt, schema=output_schema(), max_tokens=1400,
        )
        draft = validate_pulse(response.text, stories)
    except (LLMError, ValueError) as exc:
        message = getattr(exc, "message", None) or str(exc)
        await _fail(database, token, message[:300])
        logger.info("Paddock Pulse generation failed: %s", type(exc).__name__)
        return "failed"

    await _save(database, token, draft, provider=model.provider, model_name=model.model)
    return "ready"


async def _claim(
    session: AsyncSession,
    token: str,
    stories: list[EvidenceStory],
    race: RaceContext,
    *,
    force: bool,
) -> tuple[str, str]:
    now = datetime.now(UTC)
    row = await session.scalar(select(Briefing).where(Briefing.fingerprint == token))
    prompt = build_prompt(stories, race)
    if row is None:
        session.add(
            Briefing(
                fingerprint=token,
                status=BriefingStatus.GENERATING.value,
                prompt_version=PROMPT_VERSION,
                generation_started_at=now,
                payload={},
            )
        )
        await session.flush()
        return "go", prompt
    if _busy(row, now):
        return "busy", prompt
    unchanged = (
        row.status == BriefingStatus.READY.value
        and row.generation_started_at is None
        and not row.error_message
        and not force
    )
    if unchanged:
        return "unchanged", prompt
    if row.status == BriefingStatus.FAILED.value and not force:
        return "skipped", prompt
    row.generation_started_at = now
    row.prompt_version = PROMPT_VERSION
    if row.status != BriefingStatus.READY.value:
        row.status = BriefingStatus.GENERATING.value
    await session.flush()
    return "go", prompt


async def _save(database: Database, token: str, draft, *, provider: str, model_name: str) -> None:
    now = datetime.now(UTC)
    async with database.session_scope() as session:
        row = await session.scalar(select(Briefing).where(Briefing.fingerprint == token))
        if row is None:
            return
        row.status = BriefingStatus.READY.value
        row.headline = draft.headline
        row.payload = draft.model_dump()
        row.model_provider = provider
        row.model_name = model_name
        row.prompt_version = PROMPT_VERSION
        row.error_message = None
        row.generation_started_at = None
        row.finished_at = now
        await session.execute(delete(BriefingStory).where(BriefingStory.briefing_id == row.id))
        for story_id in {item.story_id for item in draft.developments}:
            session.add(BriefingStory(briefing_id=row.id, story_id=UUID(story_id)))


async def _fail(database: Database, token: str, message: str) -> None:
    now = datetime.now(UTC)
    async with database.session_scope() as session:
        row = await session.scalar(select(Briefing).where(Briefing.fingerprint == token))
        if row is None:
            return
        row.error_message = message
        row.generation_started_at = None
        row.finished_at = now
        if row.headline:
            row.status = BriefingStatus.READY.value
        else:
            row.status = BriefingStatus.FAILED.value


async def describe_pulse(
    session: AsyncSession,
    settings: Settings,
    *,
    drivers: list[str] | None = None,
    constructors: list[str] | None = None,
    categories: list[str] | None = None,
) -> dict:
    """Saved briefing plus a freshness word. Does not call a model."""
    prefs = preference_key(drivers or [], constructors or [], categories or [])
    stories, race = await load_evidence(session, prefs)
    model_name = settings.ollama_model if settings.llm_provider == "ollama" else settings.gemini_model
    token = fingerprint(stories, race, model=model_name, prefs=prefs) if stories else "empty"
    ready = await session.scalar(
        select(Briefing)
        .where(Briefing.status == BriefingStatus.READY.value)
        .order_by(Briefing.finished_at.desc().nulls_last())
        .limit(1)
    )
    current = await session.scalar(select(Briefing).where(Briefing.fingerprint == token))
    enabled = settings.llm_provider != "none"
    now = datetime.now(UTC)
    generating = current is not None and _busy(current, now)
    content = ready
    if generating:
        state = "generating"
    elif content is None and current is not None and current.status == BriefingStatus.FAILED.value:
        state = "failed"
    elif content is None:
        state = "disabled" if not enabled else "unavailable"
    elif content.fingerprint != token:
        state = "stale"
    elif content.error_message:
        state = "failed"
    else:
        state = "fresh"
    payload = content.payload if content and content.payload else {}
    error = None
    if current is not None and current.error_message and state in {"failed", "stale", "generating"}:
        error = current.error_message
    elif content is not None and content.error_message and state == "failed":
        error = content.error_message
    return {
        "state": state,
        "model_enabled": enabled,
        "headline": content.headline if content else None,
        "developments": list(payload.get("developments") or []) if content else [],
        "open_questions": list(payload.get("open_questions") or []) if content else [],
        "watch_items": list(payload.get("watch_items") or []) if content else [],
        "generated_at": content.finished_at if content else None,
        "model_provider": content.model_provider if content else None,
        "model_name": content.model_name if content else None,
        "prompt_version": content.prompt_version if content else None,
        "error": error,
    }
