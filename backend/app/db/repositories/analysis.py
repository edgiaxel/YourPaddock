"""Persistence for item processing: extraction rows, entity links, story links and story aggregates.

Callers own the transaction (functions only flush). Writes are idempotent: extraction rows are
unique per (item, content hash), entity links per (item, type, key), story links per (story, item).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import EntityMethod, ExtractionStatus, SourceType, StoryItemRelationship
from app.db.models import (
    Circuit,
    Claim,
    Constructor,
    Driver,
    ItemEntity,
    ItemExtraction,
    Race,
    Season,
    Source,
    SourceItem,
    SourceItemVersion,
    Story,
    StoryItem,
)
from app.services.entities import ConstructorRecordRef, DriverRecordRef, EntityRef, RaceRecordRef

# When an item was published, or when we first saw it if the publisher gives no date.
EVENT_AT = func.coalesce(SourceItem.published_at, SourceItem.first_seen_at)

NEWS_SOURCE = Source.source_type != SourceType.API.value
# Steward decisions and document indexes are not the news feed.
ARTICLE_ITEM = SourceItem.item_type.is_distinct_from("document")


def current_extraction_join():
    """ON clause joining an item to the extraction of its CURRENT content."""
    return and_(
        ItemExtraction.source_item_id == SourceItem.id,
        ItemExtraction.content_hash == SourceItem.content_hash,
    )


@dataclass(frozen=True)
class PendingItem:
    item: SourceItem
    source: Source
    version: SourceItemVersion


async def items_needing_processing(session: AsyncSession, *, limit: int) -> list[PendingItem]:
    """News items whose current content has no processing row yet, oldest first."""
    stmt = (
        select(SourceItem, Source, SourceItemVersion)
        .join(Source, Source.id == SourceItem.source_id)
        .join(
            SourceItemVersion,
            and_(
                SourceItemVersion.source_item_id == SourceItem.id,
                SourceItemVersion.content_hash == SourceItem.content_hash,
            ),
        )
        .outerjoin(ItemExtraction, current_extraction_join())
        .where(ItemExtraction.id.is_(None), SourceItem.is_available.is_(True), NEWS_SOURCE)
        .order_by(EVENT_AT.asc(), SourceItem.id)
        .limit(limit)
    )
    return [PendingItem(i, s, v) for i, s, v in (await session.execute(stmt)).all()]


async def count_items_needing_processing(session: AsyncSession) -> int:
    stmt = (
        select(func.count(SourceItem.id))
        .join(Source, Source.id == SourceItem.source_id)
        .outerjoin(ItemExtraction, current_extraction_join())
        .where(ItemExtraction.id.is_(None), SourceItem.is_available.is_(True), NEWS_SOURCE)
    )
    return int(await session.scalar(stmt) or 0)


async def load_matcher_records(
    session: AsyncSession,
) -> tuple[list[DriverRecordRef], list[ConstructorRecordRef], list[RaceRecordRef]]:
    drivers = [
        DriverRecordRef(d.external_id, d.given_name, d.family_name)
        for d in (await session.scalars(select(Driver))).all()
    ]
    constructors = [
        ConstructorRecordRef(c.external_id, c.name) for c in (await session.scalars(select(Constructor))).all()
    ]
    rows = await session.execute(
        select(Race.id, Season.year, Race.name, Circuit.name, Circuit.locality)
        .join(Season, Season.id == Race.season_id)
        .outerjoin(Circuit, Circuit.id == Race.circuit_id)
    )
    races = [RaceRecordRef(rid, year, name, cname, loc) for rid, year, name, cname, loc in rows.all()]
    return drivers, constructors, races


async def insert_extraction(session: AsyncSession, values: dict[str, Any]) -> ItemExtraction | None:
    """Insert the processing row for one content version; None if it already exists."""
    stmt = (
        pg_insert(ItemExtraction)
        .values(**values)
        .on_conflict_do_nothing(index_elements=[ItemExtraction.source_item_id, ItemExtraction.content_hash])
        .returning(ItemExtraction.id)
    )
    extraction_id = await session.scalar(stmt)
    if extraction_id is None:
        return None
    return await session.get(ItemExtraction, extraction_id)


async def replace_entities(
    session: AsyncSession, source_item_id: UUID, refs: Sequence[EntityRef], method: EntityMethod
) -> None:
    """Make ``method``'s links for the item exactly ``refs`` (content may have changed)."""
    await session.execute(
        delete(ItemEntity).where(ItemEntity.source_item_id == source_item_id, ItemEntity.method == method.value)
    )
    await add_entities(session, source_item_id, refs, method)


async def add_entities(
    session: AsyncSession, source_item_id: UUID, refs: Sequence[EntityRef], method: EntityMethod
) -> None:
    if not refs:
        return
    rows = {
        (r.type.value, r.key): {
            "source_item_id": source_item_id, "entity_type": r.type.value, "entity_key": r.key,
            "name": r.name, "method": method.value,
        }
        for r in refs
    }
    await session.execute(pg_insert(ItemEntity).values(list(rows.values())).on_conflict_do_nothing())


async def entity_keys_for_items(
    session: AsyncSession, item_ids: Sequence[UUID]
) -> dict[UUID, frozenset[tuple[str, str]]]:
    if not item_ids:
        return {}
    rows = await session.execute(
        select(ItemEntity.source_item_id, ItemEntity.entity_type, ItemEntity.entity_key)
        .where(ItemEntity.source_item_id.in_(list(item_ids)))
    )
    out: dict[UUID, set[tuple[str, str]]] = {}
    for item_id, etype, key in rows.all():
        out.setdefault(item_id, set()).add((etype, key))
    return {k: frozenset(v) for k, v in out.items()}


async def story_id_for_item(session: AsyncSession, source_item_id: UUID) -> UUID | None:
    return await session.scalar(
        select(StoryItem.story_id).where(StoryItem.source_item_id == source_item_id)
        .order_by(StoryItem.linked_at, StoryItem.story_id).limit(1)
    )


@dataclass(frozen=True)
class CandidateRow:
    story_id: UUID
    item_id: UUID
    title: str
    excerpt: str | None
    category: str | None
    event_at: datetime


async def candidate_story_items(
    session: AsyncSession, *, earliest: datetime, latest: datetime, max_stories: int = 300
) -> list[CandidateRow]:
    """Items of stories active in [earliest, latest], for the grouping comparison."""
    story_ids = (
        select(Story.id)
        .where(Story.last_updated_at >= earliest, or_(Story.first_published_at.is_(None),
                                                      Story.first_published_at <= latest))
        .order_by(Story.last_updated_at.desc(), Story.id)
        .limit(max_stories)
        .scalar_subquery()
    )
    stmt = (
        select(StoryItem.story_id, SourceItem.id, SourceItem.title, SourceItem.normalized_text,
               ItemExtraction.category, EVENT_AT)
        .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
        .outerjoin(ItemExtraction, current_extraction_join())
        .where(StoryItem.story_id.in_(story_ids))
        .order_by(StoryItem.story_id, SourceItem.id)
    )
    return [CandidateRow(*row) for row in (await session.execute(stmt)).all()]


async def link_item(
    session: AsyncSession, *, story_id: UUID, source_item_id: UUID, reason: str | None, score: float | None,
) -> None:
    await session.execute(
        pg_insert(StoryItem)
        .values(story_id=story_id, source_item_id=source_item_id,
                relationship_type=StoryItemRelationship.SUPPORTS.value, link_reason=reason, link_score=score)
        .on_conflict_do_nothing()
    )
    # Claims extracted before the item was grouped follow it into the story.
    await session.execute(
        update(Claim).where(Claim.source_item_id == source_item_id, Claim.story_id.is_(None)).values(story_id=story_id)
    )


@dataclass(frozen=True)
class StoryMemberRow:
    item_id: UUID
    source_id: UUID
    title: str
    published_at: datetime | None
    first_seen_at: datetime
    last_changed_at: datetime | None
    extraction: ItemExtraction | None


async def story_members(session: AsyncSession, story_id: UUID) -> list[StoryMemberRow]:
    """Items of a story with their current extraction, in timeline order."""
    last_change = (
        select(func.max(SourceItemVersion.observed_at))
        .where(SourceItemVersion.source_item_id == SourceItem.id)
        .correlate(SourceItem)
        .scalar_subquery()
    )
    stmt = (
        select(SourceItem.id, SourceItem.source_id, SourceItem.title, SourceItem.published_at,
               SourceItem.first_seen_at, last_change, ItemExtraction)
        .join(StoryItem, StoryItem.source_item_id == SourceItem.id)
        .outerjoin(ItemExtraction, current_extraction_join())
        .where(StoryItem.story_id == story_id)
        .order_by(EVENT_AT.asc(), SourceItem.id)
    )
    return [StoryMemberRow(*row) for row in (await session.execute(stmt)).all()]


async def extractions_for_model(
    session: AsyncSession, *, max_attempts: int, limit: int
) -> list[tuple[ItemExtraction, SourceItem, Source]]:
    """Current-content rows still waiting for (or retrying) model extraction, newest first."""
    stmt = (
        select(ItemExtraction, SourceItem, Source)
        .join(SourceItem, current_extraction_join())
        .join(Source, Source.id == SourceItem.source_id)
        .where(
            SourceItem.is_available.is_(True),
            or_(
                ItemExtraction.status.in_([ExtractionStatus.PENDING.value, ExtractionStatus.SKIPPED.value]),
                and_(ItemExtraction.status == ExtractionStatus.FAILED.value, ItemExtraction.attempts < max_attempts),
            ),
        )
        .order_by(EVENT_AT.desc(), SourceItem.id)
        .limit(limit)
    )
    return [tuple(row) for row in (await session.execute(stmt)).all()]  # type: ignore[misc]


async def count_extractions_waiting(session: AsyncSession, *, max_attempts: int) -> int:
    stmt = (
        select(func.count(ItemExtraction.id))
        .join(SourceItem, current_extraction_join())
        .where(
            SourceItem.is_available.is_(True),
            or_(
                ItemExtraction.status.in_([ExtractionStatus.PENDING.value, ExtractionStatus.SKIPPED.value]),
                and_(ItemExtraction.status == ExtractionStatus.FAILED.value, ItemExtraction.attempts < max_attempts),
            ),
        )
    )
    return int(await session.scalar(stmt) or 0)
