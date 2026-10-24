"""Read queries for the news feed, development timeline, story detail, facets and freshness.

Filters run against persisted rows (never live fetches). ``EVENT_AT`` is
``coalesce(published_at, first_seen_at)`` so items whose publisher gives no date still sort.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, exists, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import EntityType, RefreshStatus, SourceType
from app.db.models import (
    Claim,
    ItemEntity,
    ItemExtraction,
    RefreshRun,
    RefreshRunSource,
    Source,
    SourceItem,
    SourceItemVersion,
    Story,
    StoryItem,
)
from app.db.repositories.analysis import ARTICLE_ITEM, EVENT_AT, NEWS_SOURCE, current_extraction_join

SUCCESS_STATUSES = (RefreshStatus.SUCCESS.value, RefreshStatus.PARTIAL_SUCCESS.value)

LAST_CHANGED_AT = (
    select(func.max(SourceItemVersion.observed_at))
    .where(SourceItemVersion.source_item_id == SourceItem.id)
    .correlate(SourceItem)
    .scalar_subquery()
)
VERSION_COUNT = (
    select(func.count(SourceItemVersion.id))
    .where(SourceItemVersion.source_item_id == SourceItem.id)
    .correlate(SourceItem)
    .scalar_subquery()
)
# One story per item (grouping is sticky; an item is almost always in exactly one).
PRIMARY_STORY_ID = (
    select(StoryItem.story_id)
    .where(StoryItem.source_item_id == SourceItem.id)
    .order_by(StoryItem.linked_at, StoryItem.story_id)
    .limit(1)
    .correlate(SourceItem)
    .scalar_subquery()
)


@dataclass
class NewsQuery:
    q: str | None = None
    label: str | None = None
    category: str | None = None
    source_slug: str | None = None
    driver: str | None = None
    constructor: str | None = None
    race: str | None = None
    regulation: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    since: datetime | None = None
    min_importance: int | None = None
    one_per_story: bool = False
    story_id: UUID | None = None
    page: int = 1
    page_size: int = 20


@dataclass
class StoryQuery:
    q: str | None = None
    category: str | None = None
    status: str | None = None
    driver: str | None = None
    constructor: str | None = None
    race: str | None = None
    page: int = 1
    page_size: int = 20


@dataclass
class NewsRow:
    item: SourceItem
    source: Source
    extraction: ItemExtraction | None
    story_id: UUID | None
    story_title: str | None
    event_at: datetime
    last_changed_at: datetime | None
    version_count: int
    link_reason: str | None = None
    link_score: Any = None
    linked_at: datetime | None = None
    uncertainties: list[str] = field(default_factory=list)


@dataclass
class StoryAgg:
    story: Story
    item_count: int
    source_count: int
    labels: list[str]
    lead_item_id: UUID | None
    lead_title: str | None
    lead_url: str | None
    lead_source_name: str | None
    lead_image_url: str | None
    last_analysed_at: datetime | None


def _https_image(metadata: object) -> str | None:
    if not isinstance(metadata, dict):
        return None
    url = metadata.get("image_url")
    return url if isinstance(url, str) and url.startswith("https://") else None


def _ilike_pattern(raw: str) -> str:
    escaped = raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _entity_exists(entity_type: EntityType, key: str):
    return exists(
        select(1).where(
            ItemEntity.source_item_id == SourceItem.id,
            ItemEntity.entity_type == entity_type.value,
            ItemEntity.entity_key == key,
        )
    )


def _search_match(term: str):
    pattern = _ilike_pattern(term)
    return or_(
        SourceItem.title.ilike(pattern, escape="\\"),
        SourceItem.normalized_text.ilike(pattern, escape="\\"),
        ItemExtraction.summary.ilike(pattern, escape="\\"),
        exists(
            select(1).where(
                Claim.source_item_id == SourceItem.id,
                Claim.claim_text.ilike(pattern, escape="\\"),
            )
        ),
        exists(
            select(1).where(
                ItemEntity.source_item_id == SourceItem.id,
                ItemEntity.name.ilike(pattern, escape="\\"),
            )
        ),
    )


def _apply_news_filters(stmt: Select, query: NewsQuery, *, skip: set[str] | None = None) -> Select:
    skip = skip or set()
    if query.q and "q" not in skip and query.q.strip():
        stmt = stmt.where(_search_match(query.q.strip()))
    if query.label and "label" not in skip:
        stmt = stmt.where(ItemExtraction.label == query.label)
    if query.category and "category" not in skip:
        stmt = stmt.where(ItemExtraction.category == query.category)
    if query.source_slug and "source" not in skip:
        stmt = stmt.where(Source.slug == query.source_slug)
    if query.driver and "driver" not in skip:
        stmt = stmt.where(_entity_exists(EntityType.DRIVER, query.driver))
    if query.constructor and "constructor" not in skip:
        stmt = stmt.where(_entity_exists(EntityType.CONSTRUCTOR, query.constructor))
    if query.race and "race" not in skip:
        stmt = stmt.where(_entity_exists(EntityType.RACE, query.race))
    if query.regulation and "regulation" not in skip:
        stmt = stmt.where(_entity_exists(EntityType.REGULATION, query.regulation))
    if query.date_from and "date_from" not in skip:
        stmt = stmt.where(EVENT_AT >= query.date_from)
    if query.date_to and "date_to" not in skip:
        stmt = stmt.where(EVENT_AT <= query.date_to)
    if query.since and "since" not in skip:
        stmt = stmt.where(or_(EVENT_AT >= query.since, LAST_CHANGED_AT >= query.since))
    if query.min_importance is not None and "min_importance" not in skip:
        stmt = stmt.where(ItemExtraction.importance >= query.min_importance)
    if query.story_id and "story_id" not in skip:
        stmt = stmt.where(PRIMARY_STORY_ID == query.story_id)
    return stmt


def _news_from() -> Select:
    return (
        select(SourceItem.id, EVENT_AT.label("event_at"), PRIMARY_STORY_ID.label("story_id"))
        .join(Source, Source.id == SourceItem.source_id)
        .outerjoin(ItemExtraction, current_extraction_join())
        .where(SourceItem.is_available.is_(True), NEWS_SOURCE, ARTICLE_ITEM)
    )


async def list_news(session: AsyncSession, query: NewsQuery) -> tuple[list[NewsRow], int]:
    base = _apply_news_filters(_news_from(), query)
    if query.one_per_story:
        ranked = base.add_columns(
            func.row_number()
            .over(
                partition_by=func.coalesce(PRIMARY_STORY_ID, SourceItem.id),
                order_by=(EVENT_AT.desc(), SourceItem.id.desc()),
            )
            .label("rn")
        ).subquery()
        picked = (
            select(ranked.c.id.label("id"), ranked.c.event_at.label("event_at"))
            .where(ranked.c.rn == 1)
            .subquery()
        )
        count = int(await session.scalar(select(func.count()).select_from(picked)) or 0)
        page = (
            select(picked.c.id)
            .order_by(picked.c.event_at.desc(), picked.c.id.desc())
            .offset((query.page - 1) * query.page_size)
            .limit(query.page_size)
        )
        ids = list((await session.scalars(page)).all())
    else:
        count = int(await session.scalar(select(func.count()).select_from(base.subquery())) or 0)
        page = (
            base.order_by(EVENT_AT.desc(), SourceItem.id.desc())
            .offset((query.page - 1) * query.page_size)
            .limit(query.page_size)
        )
        ids = [row[0] for row in (await session.execute(page)).all()]
    return await load_news_rows(session, ids), count


async def load_news_rows(session: AsyncSession, item_ids: list[UUID]) -> list[NewsRow]:
    if not item_ids:
        return []
    stmt = (
        select(
            SourceItem,
            Source,
            ItemExtraction,
            Story.id,
            Story.title,
            EVENT_AT,
            LAST_CHANGED_AT,
            VERSION_COUNT,
        )
        .join(Source, Source.id == SourceItem.source_id)
        .outerjoin(ItemExtraction, current_extraction_join())
        .outerjoin(Story, Story.id == PRIMARY_STORY_ID)
        .where(SourceItem.id.in_(item_ids))
    )
    by_id: dict[UUID, NewsRow] = {}
    for item, source, extraction, story_id, story_title, event_at, last_changed, versions in (
        await session.execute(stmt)
    ).all():
        by_id[item.id] = NewsRow(
            item=item,
            source=source,
            extraction=extraction,
            story_id=story_id,
            story_title=story_title,
            event_at=event_at,
            last_changed_at=last_changed,
            version_count=int(versions or 0),
        )
    return [by_id[i] for i in item_ids if i in by_id]


async def story_item_counts(session: AsyncSession, story_ids: list[UUID]) -> dict[UUID, int]:
    if not story_ids:
        return {}
    rows = await session.execute(
        select(StoryItem.story_id, func.count(StoryItem.source_item_id)).where(
            StoryItem.story_id.in_(story_ids)
        ).group_by(StoryItem.story_id)
    )
    return {sid: int(n) for sid, n in rows.all()}


async def entities_for_items(session: AsyncSession, item_ids: list[UUID]) -> dict[UUID, list[ItemEntity]]:
    if not item_ids:
        return {}
    rows = (
        await session.scalars(
            select(ItemEntity)
            .where(ItemEntity.source_item_id.in_(item_ids))
            .order_by(ItemEntity.entity_type, ItemEntity.name, ItemEntity.entity_key)
        )
    ).all()
    out: dict[UUID, list[ItemEntity]] = {}
    for row in rows:
        out.setdefault(row.source_item_id, []).append(row)
    return out


async def list_stories(session: AsyncSession, query: StoryQuery) -> tuple[list[StoryAgg], int]:
    item_exists = exists(
        select(1)
        .select_from(StoryItem)
        .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
        .join(Source, Source.id == SourceItem.source_id)
        .where(StoryItem.story_id == Story.id, SourceItem.is_available.is_(True), NEWS_SOURCE, ARTICLE_ITEM)
    )
    stmt = select(Story.id).where(item_exists)
    if query.category:
        stmt = stmt.where(Story.category == query.category)
    if query.status:
        stmt = stmt.where(Story.status == query.status)
    if query.q and query.q.strip():
        pattern = _ilike_pattern(query.q.strip())
        stmt = stmt.where(
            or_(
                Story.title.ilike(pattern, escape="\\"),
                Story.summary.ilike(pattern, escape="\\"),
                exists(
                    select(1)
                    .select_from(StoryItem)
                    .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
                    .where(
                        StoryItem.story_id == Story.id,
                        or_(
                            SourceItem.title.ilike(pattern, escape="\\"),
                            SourceItem.normalized_text.ilike(pattern, escape="\\"),
                        ),
                    )
                ),
            )
        )
    for etype, key in (
        (EntityType.DRIVER, query.driver),
        (EntityType.CONSTRUCTOR, query.constructor),
        (EntityType.RACE, query.race),
    ):
        if key:
            stmt = stmt.where(
                exists(
                    select(1)
                    .select_from(StoryItem)
                    .join(ItemEntity, ItemEntity.source_item_id == StoryItem.source_item_id)
                    .where(
                        StoryItem.story_id == Story.id,
                        ItemEntity.entity_type == etype.value,
                        ItemEntity.entity_key == key,
                    )
                )
            )

    count = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    ordered = (
        select(Story.id)
        .where(Story.id.in_(stmt))
        .order_by(Story.last_updated_at.desc(), Story.id.desc())
        .offset((query.page - 1) * query.page_size)
        .limit(query.page_size)
    )
    ids = list((await session.scalars(ordered)).all())
    return await load_story_aggs(session, ids), count


async def load_story_aggs(session: AsyncSession, story_ids: list[UUID]) -> list[StoryAgg]:
    if not story_ids:
        return []
    stories = {
        s.id: s
        for s in (await session.scalars(select(Story).where(Story.id.in_(story_ids)))).all()
    }
    # Lead = earliest EVENT_AT item; labels/source counts from current extractions.
    lead_rn = (
        select(
            StoryItem.story_id,
            SourceItem.id.label("item_id"),
            SourceItem.title,
            SourceItem.canonical_url,
            SourceItem.raw_metadata,
            Source.name.label("source_name"),
            func.row_number()
            .over(partition_by=StoryItem.story_id, order_by=(EVENT_AT.asc(), SourceItem.id.asc()))
            .label("rn"),
        )
        .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
        .join(Source, Source.id == SourceItem.source_id)
        .where(StoryItem.story_id.in_(story_ids), SourceItem.is_available.is_(True))
        .subquery()
    )
    leads = {
        row.story_id: row
        for row in (await session.execute(select(lead_rn).where(lead_rn.c.rn == 1))).all()
    }
    counts = await session.execute(
        select(
            StoryItem.story_id,
            func.count(StoryItem.source_item_id),
            func.count(func.distinct(SourceItem.source_id)),
        )
        .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
        .where(StoryItem.story_id.in_(story_ids), SourceItem.is_available.is_(True))
        .group_by(StoryItem.story_id)
    )
    count_map = {sid: (int(n), int(sources)) for sid, n, sources in counts.all()}
    label_rows = await session.execute(
        select(StoryItem.story_id, ItemExtraction.label)
        .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
        .join(ItemExtraction, current_extraction_join())
        .where(StoryItem.story_id.in_(story_ids), SourceItem.is_available.is_(True))
    )
    labels: dict[UUID, list[str]] = {}
    for sid, label in label_rows.all():
        bucket = labels.setdefault(sid, [])
        if label not in bucket:
            bucket.append(label)
    analysed = await session.execute(
        select(StoryItem.story_id, func.max(ItemExtraction.extracted_at))
        .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
        .join(ItemExtraction, current_extraction_join())
        .where(StoryItem.story_id.in_(story_ids), ItemExtraction.extracted_at.is_not(None))
        .group_by(StoryItem.story_id)
    )
    analysed_map = {sid: at for sid, at in analysed.all()}

    out: list[StoryAgg] = []
    for sid in story_ids:
        story = stories.get(sid)
        if story is None:
            continue
        lead = leads.get(sid)
        n, sources = count_map.get(sid, (0, 0))
        out.append(
            StoryAgg(
                story=story,
                item_count=n,
                source_count=sources,
                labels=labels.get(sid, []),
                lead_item_id=lead.item_id if lead else None,
                lead_title=lead.title if lead else None,
                lead_url=lead.canonical_url if lead else None,
                lead_source_name=lead.source_name if lead else None,
                lead_image_url=_https_image(lead.raw_metadata) if lead else None,
                last_analysed_at=analysed_map.get(sid),
            )
        )
    return out


async def get_story(session: AsyncSession, story_id: UUID) -> Story | None:
    return await session.get(Story, story_id)


async def story_timeline(session: AsyncSession, story_id: UUID) -> list[NewsRow]:
    stmt = (
        select(
            SourceItem,
            Source,
            ItemExtraction,
            StoryItem.link_reason,
            StoryItem.link_score,
            StoryItem.linked_at,
            EVENT_AT,
            LAST_CHANGED_AT,
            VERSION_COUNT,
        )
        .join(StoryItem, StoryItem.source_item_id == SourceItem.id)
        .join(Source, Source.id == SourceItem.source_id)
        .outerjoin(ItemExtraction, current_extraction_join())
        .where(StoryItem.story_id == story_id, SourceItem.is_available.is_(True))
        .order_by(EVENT_AT.asc(), SourceItem.id.asc())
    )
    rows: list[NewsRow] = []
    for item, source, extraction, reason, score, linked_at, event_at, last_changed, versions in (
        await session.execute(stmt)
    ).all():
        rows.append(
            NewsRow(
                item=item,
                source=source,
                extraction=extraction,
                story_id=story_id,
                story_title=None,
                event_at=event_at,
                last_changed_at=last_changed,
                version_count=int(versions or 0),
                link_reason=reason,
                link_score=score,
                linked_at=linked_at,
                uncertainties=list(extraction.uncertainties) if extraction is not None else [],
            )
        )
    return rows


async def claims_for_items(session: AsyncSession, item_ids: list[UUID]) -> dict[UUID, list[Claim]]:
    if not item_ids:
        return {}
    rows = (
        await session.scalars(
            select(Claim).where(Claim.source_item_id.in_(item_ids)).order_by(Claim.created_at, Claim.id)
        )
    ).all()
    out: dict[UUID, list[Claim]] = {}
    for row in rows:
        out.setdefault(row.source_item_id, []).append(row)
    return out


async def related_story_ids(session: AsyncSession, story_id: UUID, *, limit: int = 5) -> list[UUID]:
    """Stories that share at least two entity keys with ``story_id``, newest first."""
    mine = (
        select(ItemEntity.entity_type, ItemEntity.entity_key)
        .join(StoryItem, StoryItem.source_item_id == ItemEntity.source_item_id)
        .where(StoryItem.story_id == story_id)
        .distinct()
        .subquery()
    )
    shared = (
        select(StoryItem.story_id, func.count(func.distinct(ItemEntity.entity_key)))
        .join(ItemEntity, ItemEntity.source_item_id == StoryItem.source_item_id)
        .join(
            mine,
            and_(
                ItemEntity.entity_type == mine.c.entity_type,
                ItemEntity.entity_key == mine.c.entity_key,
            ),
        )
        .where(StoryItem.story_id != story_id)
        .group_by(StoryItem.story_id)
        .having(func.count(func.distinct(ItemEntity.entity_key)) >= 2)
        .subquery()
    )
    stmt = (
        select(shared.c.story_id)
        .join(Story, Story.id == shared.c.story_id)
        .order_by(Story.last_updated_at.desc(), Story.id)
        .limit(limit)
    )
    return list((await session.scalars(stmt)).all())


async def entities_for_stories(session: AsyncSession, story_ids: list[UUID]) -> dict[UUID, list[ItemEntity]]:
    if not story_ids:
        return {}
    rows = await session.execute(
        select(StoryItem.story_id, ItemEntity)
        .join(ItemEntity, ItemEntity.source_item_id == StoryItem.source_item_id)
        .where(StoryItem.story_id.in_(story_ids))
        .order_by(ItemEntity.entity_type, ItemEntity.name)
    )
    out: dict[UUID, list[ItemEntity]] = {}
    seen: dict[UUID, set[tuple[str, str]]] = {}
    for sid, entity in rows.all():
        key = (entity.entity_type, entity.entity_key)
        if key in seen.setdefault(sid, set()):
            continue
        seen[sid].add(key)
        out.setdefault(sid, []).append(entity)
    return out


@dataclass
class FacetCount:
    key: str
    name: str
    count: int


async def facet_counts(session: AsyncSession, query: NewsQuery) -> dict[str, list[FacetCount]]:
    """Counts on the filtered set; each dimension ignores its own filter."""

    async def _count(column, skip: str, *, names: dict[str, str] | None = None) -> list[FacetCount]:
        stmt = _apply_news_filters(_news_from(), query, skip={skip})
        inner = stmt.subquery()
        # Re-join the column's table via item id.
        if column is ItemExtraction.label or column is ItemExtraction.category:
            grouped = (
                select(column, func.count(func.distinct(SourceItem.id)))
                .select_from(SourceItem)
                .outerjoin(ItemExtraction, current_extraction_join())
                .where(SourceItem.id.in_(select(inner.c.id)), column.is_not(None))
                .group_by(column)
                .order_by(func.count(func.distinct(SourceItem.id)).desc(), column)
            )
        elif column is Source.slug:
            grouped = (
                select(Source.slug, Source.name, func.count(func.distinct(SourceItem.id)))
                .select_from(SourceItem)
                .join(Source, Source.id == SourceItem.source_id)
                .where(SourceItem.id.in_(select(inner.c.id)))
                .group_by(Source.slug, Source.name)
                .order_by(func.count(func.distinct(SourceItem.id)).desc(), Source.name)
            )
            rows = (await session.execute(grouped)).all()
            return [FacetCount(slug, name, int(n)) for slug, name, n in rows]
        else:
            return []
        return [
            FacetCount(str(key), (names or {}).get(str(key), str(key)), int(n))
            for key, n in (await session.execute(grouped)).all()
        ]

    async def _entity_facet(etype: EntityType, skip: str) -> list[FacetCount]:
        stmt = _apply_news_filters(_news_from(), query, skip={skip})
        inner = stmt.subquery()
        grouped = (
            select(ItemEntity.entity_key, ItemEntity.name, func.count(func.distinct(ItemEntity.source_item_id)))
            .where(
                ItemEntity.source_item_id.in_(select(inner.c.id)),
                ItemEntity.entity_type == etype.value,
            )
            .group_by(ItemEntity.entity_key, ItemEntity.name)
            .order_by(func.count(func.distinct(ItemEntity.source_item_id)).desc(), ItemEntity.name)
            .limit(30)
        )
        return [FacetCount(key, name, int(n)) for key, name, n in (await session.execute(grouped)).all()]

    return {
        "labels": await _count(ItemExtraction.label, "label"),
        "categories": await _count(ItemExtraction.category, "category"),
        "sources": await _count(Source.slug, "source"),
        "drivers": await _entity_facet(EntityType.DRIVER, "driver"),
        "constructors": await _entity_facet(EntityType.CONSTRUCTOR, "constructor"),
        "races": await _entity_facet(EntityType.RACE, "race"),
        "regulations": await _entity_facet(EntityType.REGULATION, "regulation"),
    }


async def news_sources(session: AsyncSession) -> list[Source]:
    return list(
        (
            await session.scalars(
                select(Source).where(NEWS_SOURCE).order_by(Source.name, Source.slug)
            )
        ).all()
    )


async def latest_run(session: AsyncSession) -> RefreshRun | None:
    return await session.scalar(
        select(RefreshRun).order_by(RefreshRun.started_at.desc(), RefreshRun.id).limit(1)
    )


async def latest_success(session: AsyncSession) -> RefreshRun | None:
    return await session.scalar(
        select(RefreshRun)
        .where(RefreshRun.status.in_(SUCCESS_STATUSES), RefreshRun.finished_at.is_not(None))
        .order_by(RefreshRun.finished_at.desc(), RefreshRun.id)
        .limit(1)
    )


async def previous_success(session: AsyncSession, before: datetime) -> RefreshRun | None:
    return await session.scalar(
        select(RefreshRun)
        .where(
            RefreshRun.status.in_(SUCCESS_STATUSES),
            RefreshRun.finished_at.is_not(None),
            RefreshRun.finished_at < before,
        )
        .order_by(RefreshRun.finished_at.desc(), RefreshRun.id)
        .limit(1)
    )


@dataclass
class ChangeRow:
    kind: str
    observed_at: datetime
    row: NewsRow


async def changes_since(session: AsyncSession, since: datetime | None, *, limit: int = 20) -> list[ChangeRow]:
    """Items first seen or content-changed after ``since`` (all news items when ``since`` is None)."""
    if since is None:
        is_new_expr = literal(True)
        window = literal(True)
    else:
        is_new_expr = SourceItem.first_seen_at > since
        window = or_(
            SourceItem.first_seen_at > since,
            and_(
                LAST_CHANGED_AT.is_not(None),
                LAST_CHANGED_AT > since,
                SourceItem.first_seen_at <= since,
            ),
        )
    stmt = (
        select(
            SourceItem.id,
            SourceItem.first_seen_at,
            LAST_CHANGED_AT,
            is_new_expr.label("is_new"),
        )
        .join(Source, Source.id == SourceItem.source_id)
        .where(SourceItem.is_available.is_(True), NEWS_SOURCE, ARTICLE_ITEM, window)
        .order_by(func.coalesce(LAST_CHANGED_AT, SourceItem.first_seen_at).desc(), SourceItem.id.desc())
        .limit(limit)
    )
    raw = (await session.execute(stmt)).all()
    rows = await load_news_rows(session, [r[0] for r in raw])
    by_id = {r.item.id: r for r in rows}
    out: list[ChangeRow] = []
    for item_id, first_seen, last_changed, is_new in raw:
        row = by_id.get(item_id)
        if row is None:
            continue
        kind = "new" if is_new else "updated"
        observed = first_seen if kind == "new" else (last_changed or first_seen)
        out.append(ChangeRow(kind=kind, observed_at=observed, row=row))
    return out


@dataclass
class StructuredChangeRow:
    source_name: str
    items_new: int
    items_updated: int


async def structured_changes_for_run(session: AsyncSession, run_id: UUID) -> list[StructuredChangeRow]:
    stmt = (
        select(Source.name, RefreshRunSource.items_new, RefreshRunSource.items_updated)
        .join(Source, Source.id == RefreshRunSource.source_id)
        .where(
            RefreshRunSource.refresh_run_id == run_id,
            Source.source_type == SourceType.API.value,
        )
        .order_by(Source.name)
    )
    return [
        StructuredChangeRow(name, int(new), int(updated))
        for name, new, updated in (await session.execute(stmt)).all()
        if new or updated
    ]


def freshness_state(source: Source, *, now: datetime, stale_after: float) -> str:
    if source.last_attempt_at is None:
        return "never"
    last_failed = source.last_error and (
        source.last_success_at is None or source.last_attempt_at >= source.last_success_at
    )
    if last_failed:
        return "failed"
    if source.last_success_at is None:
        return "never"
    if now - source.last_success_at > timedelta(seconds=stale_after):
        return "stale"
    return "fresh"
