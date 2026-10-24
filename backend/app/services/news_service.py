"""Assemble news, story and freshness responses from persisted rows.

Overview, the news feed and story detail all call these functions so they show the same records.
"""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.enums import ClaimType, EntityType, ExtractionStatus, ReportLabel, StoryCategory
from app.db.models import Claim, ItemEntity, ItemExtraction, RefreshRun, Source, SourceItem
from app.db.session import Database
from app.sources.article_body import fetch_article_text
from app.db.repositories import news as repo
from app.db.repositories.news import NewsQuery, NewsRow, StoryAgg, StoryQuery, _https_image
from app.schemas.news import (
    AIStatusResponse,
    ChangeItem,
    ChangesResponse,
    ClaimOut,
    ClaimsByType,
    EntityOut,
    FacetValue,
    LeadItem,
    ModelProvenance,
    NewsFacets,
    NewsItemOut,
    NewsListResponse,
    RefreshBrief,
    SourceFreshness,
    SourceRef,
    StoryCard,
    StoryDetail,
    StoryItemOut,
    StoryListResponse,
    StoryRef,
    StructuredChange,
)
from app.schemas.refresh import RefreshError

Clock = Callable[[], datetime]


def _source_ref(source: Source) -> SourceRef:
    return SourceRef(
        id=source.id,
        slug=source.slug,
        name=source.name,
        source_type=source.source_type,
        attribution_text=source.attribution_text,
    )


def _entity_out(entity: ItemEntity) -> EntityOut:
    return EntityOut(type=EntityType(entity.entity_type), key=entity.entity_key, name=entity.name)


def _summary_provenance(extraction: ItemExtraction | None) -> ModelProvenance | None:
    if extraction is None or extraction.status != ExtractionStatus.COMPLETED.value or not extraction.summary:
        return None
    if not extraction.model_provider or not extraction.model_name:
        return None
    return ModelProvenance(
        provider=extraction.model_provider,
        model=extraction.model_name,
        prompt_version=extraction.prompt_version,
        generated_at=extraction.extracted_at,
    )


def _story_summary_provenance(story) -> ModelProvenance | None:
    if not story.summary or not story.summary_model_provider or not story.summary_model_name:
        return None
    return ModelProvenance(
        provider=story.summary_model_provider,
        model=story.summary_model_name,
        prompt_version=story.summary_prompt_version,
        generated_at=story.summarized_at,
    )


def news_item_out(
    row: NewsRow,
    *,
    entities: list[ItemEntity],
    story_item_count: int = 0,
) -> NewsItemOut:
    item = row.item
    extraction = row.extraction
    story = None
    if row.story_id is not None and row.story_title is not None:
        story = StoryRef(id=row.story_id, title=row.story_title, item_count=story_item_count)
    return NewsItemOut(
        id=item.id,
        title=item.title,
        url=item.canonical_url,
        image_url=_https_image(item.raw_metadata),
        excerpt=item.normalized_text,
        author=item.author,
        published_at=item.published_at,
        first_seen_at=item.first_seen_at,
        event_at=row.event_at,
        last_changed_at=row.last_changed_at,
        version_count=row.version_count,
        source=_source_ref(row.source),
        label=ReportLabel(extraction.label) if extraction else None,
        label_basis=extraction.label_basis if extraction else None,
        category=StoryCategory(extraction.category) if extraction else None,
        importance=extraction.importance if extraction else None,
        analysis_status=ExtractionStatus(extraction.status) if extraction else None,
        summary=extraction.summary if extraction else None,
        summary_provenance=_summary_provenance(extraction),
        entities=[_entity_out(e) for e in entities],
        story=story,
    )


def _claim_out(claim: Claim) -> ClaimOut:
    provenance = None
    if claim.model_provider and claim.model_name:
        provenance = ModelProvenance(
            provider=claim.model_provider,
            model=claim.model_name,
            prompt_version=claim.prompt_version,
            generated_at=claim.created_at,
        )
    return ClaimOut(
        id=claim.id,
        source_item_id=claim.source_item_id,
        text=claim.claim_text,
        claim_type=ClaimType(claim.claim_type),
        evidence_excerpt=claim.evidence_excerpt,
        provenance=provenance,
    )


def _group_claims(claims: list[Claim]) -> ClaimsByType:
    grouped = ClaimsByType()
    for claim in claims:
        out = _claim_out(claim)
        if claim.claim_type == ClaimType.FACT.value:
            grouped.reported_as_fact.append(out)
        elif claim.claim_type == ClaimType.ANALYSIS.value:
            grouped.analysis.append(out)
        elif claim.claim_type in (ClaimType.RUMOUR.value, ClaimType.PREDICTION.value):
            grouped.unconfirmed.append(out)
        else:
            grouped.unknown.append(out)
    return grouped


def story_card(agg: StoryAgg, entities: list[ItemEntity]) -> StoryCard:
    story = agg.story
    lead = None
    if agg.lead_item_id is not None and agg.lead_title and agg.lead_url and agg.lead_source_name:
        lead = LeadItem(
            id=agg.lead_item_id,
            title=agg.lead_title,
            url=agg.lead_url,
            image_url=agg.lead_image_url,
            source_name=agg.lead_source_name,
        )
    return StoryCard(
        id=story.id,
        slug=story.slug,
        title=story.title,
        summary=story.summary,
        summary_provenance=_story_summary_provenance(story),
        category=StoryCategory(story.category),
        status=story.status,
        importance=story.importance,
        first_published_at=story.first_published_at,
        last_updated_at=story.last_updated_at,
        item_count=agg.item_count,
        source_count=agg.source_count,
        labels=[ReportLabel(label) for label in agg.labels],
        lead_item=lead,
        image_url=agg.lead_image_url,
        entities=[_entity_out(e) for e in entities],
    )


def refresh_brief(run: RefreshRun) -> RefreshBrief:
    errors: list[RefreshError] = []
    for raw in run.errors or []:
        if isinstance(raw, dict) and raw.get("message"):
            errors.append(RefreshError(source_slug=raw.get("source_slug"), message=str(raw["message"])[:500]))
    return RefreshBrief(
        id=run.id,
        status=run.status,
        trigger_type=run.trigger_type,
        phase=run.phase,
        started_at=run.started_at,
        finished_at=run.finished_at,
        items_new=run.items_new,
        items_updated=run.items_updated,
        summary=run.summary,
        errors=errors,
        analysis_error=run.analysis_error,
    )


def source_freshness(source: Source, *, now: datetime, stale_after: float) -> SourceFreshness:
    return SourceFreshness(
        id=source.id,
        slug=source.slug,
        name=source.name,
        source_type=source.source_type,
        enabled=source.enabled,
        state=repo.freshness_state(source, now=now, stale_after=stale_after),  # type: ignore[arg-type]
        last_attempt_at=source.last_attempt_at,
        last_success_at=source.last_success_at,
        last_error=source.last_error,
    )


async def _assemble_items(session: AsyncSession, rows: list[NewsRow]) -> list[NewsItemOut]:
    item_ids = [r.item.id for r in rows]
    story_ids = [r.story_id for r in rows if r.story_id is not None]
    entities = await repo.entities_for_items(session, item_ids)
    counts = await repo.story_item_counts(session, story_ids)
    return [
        news_item_out(row, entities=entities.get(row.item.id, []), story_item_count=counts.get(row.story_id, 0))
        for row in rows
    ]


async def _assemble_cards(session: AsyncSession, aggs: list[StoryAgg]) -> list[StoryCard]:
    entities = await repo.entities_for_stories(session, [a.story.id for a in aggs])
    return [story_card(agg, entities.get(agg.story.id, [])) for agg in aggs]


async def list_news(
    session: AsyncSession, settings: Settings, query: NewsQuery, *, now: datetime | None = None
) -> NewsListResponse:
    rows, total = await repo.list_news(session, query)
    items = await _assemble_items(session, rows)
    clock = now or datetime.now(UTC)
    sources = [
        source_freshness(s, now=clock, stale_after=settings.news_stale_after_seconds)
        for s in await repo.news_sources(session)
    ]
    latest = await repo.latest_run(session)
    return NewsListResponse(
        items=items,
        total=total,
        page=query.page,
        page_size=query.page_size,
        sources=sources,
        latest_refresh=refresh_brief(latest) if latest else None,
    )


async def news_facets(session: AsyncSession, query: NewsQuery) -> NewsFacets:
    counts = await repo.facet_counts(session, query)
    return NewsFacets(
        labels=[FacetValue(key=f.key, name=f.name, count=f.count) for f in counts["labels"]],
        categories=[FacetValue(key=f.key, name=f.name, count=f.count) for f in counts["categories"]],
        sources=[FacetValue(key=f.key, name=f.name, count=f.count) for f in counts["sources"]],
        drivers=[FacetValue(key=f.key, name=f.name, count=f.count) for f in counts["drivers"]],
        constructors=[FacetValue(key=f.key, name=f.name, count=f.count) for f in counts["constructors"]],
        races=[FacetValue(key=f.key, name=f.name, count=f.count) for f in counts["races"]],
        regulations=[FacetValue(key=f.key, name=f.name, count=f.count) for f in counts["regulations"]],
    )


async def list_stories(session: AsyncSession, query: StoryQuery) -> StoryListResponse:
    aggs, total = await repo.list_stories(session, query)
    return StoryListResponse(
        items=await _assemble_cards(session, aggs),
        total=total,
        page=query.page,
        page_size=query.page_size,
    )


def _stored_article(metadata: object) -> str | None:
    if not isinstance(metadata, dict):
        return None
    text = metadata.get("article_text")
    return text if isinstance(text, str) and text.strip() else None


async def fill_article_bodies(database: Database, rows: list[NewsRow], settings: Settings) -> None:
    """Fetch missing article text for story items. Document rows are left as titles and links."""

    async def one(row: NewsRow) -> None:
        if row.item.item_type == "document" or _stored_article(row.item.raw_metadata):
            return
        text = await fetch_article_text(row.item.canonical_url, user_agent=settings.source_user_agent)
        if not text:
            return
        async with database.session_scope() as session:
            stored = await session.get(SourceItem, row.item.id)
            if stored is None:
                return
            stored.raw_metadata = {**(stored.raw_metadata or {}), "article_text": text}
        row.item.raw_metadata = {**(row.item.raw_metadata or {}), "article_text": text}

    pending = [row for row in rows if row.item.item_type != "document" and not _stored_article(row.item.raw_metadata)]
    await asyncio.gather(*(one(row) for row in pending[:6]))


async def get_story(
    session: AsyncSession,
    story_id: UUID,
    *,
    database: Database | None = None,
    settings: Settings | None = None,
) -> StoryDetail | None:
    story = await repo.get_story(session, story_id)
    if story is None:
        return None
    timeline = await repo.story_timeline(session, story_id)
    if not timeline:
        return None
    if database is not None and settings is not None:
        await fill_article_bodies(database, timeline, settings)
    aggs = await repo.load_story_aggs(session, [story_id])
    if not aggs:
        return None
    cards = await _assemble_cards(session, aggs)
    card = cards[0]
    item_ids = [row.item.id for row in timeline]
    entities = await repo.entities_for_items(session, item_ids)
    claims_map = await repo.claims_for_items(session, item_ids)
    items: list[StoryItemOut] = []
    all_claims: list[Claim] = []
    for row in timeline:
        base = news_item_out(row, entities=entities.get(row.item.id, []), story_item_count=aggs[0].item_count)
        item_claims = claims_map.get(row.item.id, [])
        all_claims.extend(item_claims)
        items.append(
            StoryItemOut(
                **base.model_dump(),
                article_text=_stored_article(row.item.raw_metadata),
                link_reason=row.link_reason,
                link_score=row.link_score,
                linked_at=row.linked_at or row.item.first_seen_at,
                uncertainties=row.uncertainties,
                claims=[_claim_out(c) for c in item_claims],
            )
        )
    related_ids = await repo.related_story_ids(session, story_id)
    related = await _assemble_cards(session, await repo.load_story_aggs(session, related_ids)) if related_ids else []
    return StoryDetail(
        **card.model_dump(),
        items=items,
        claims=_group_claims(all_claims),
        related_stories=related,
        last_analysed_at=aggs[0].last_analysed_at,
    )


async def changes(session: AsyncSession, settings: Settings, *, now: datetime | None = None) -> ChangesResponse:
    latest = await repo.latest_success(session)
    previous = await repo.previous_success(session, latest.finished_at) if latest and latest.finished_at else None
    since = previous.finished_at if previous else None
    rows = await repo.changes_since(session, since)
    items = await _assemble_items(session, [r.row for r in rows])
    by_id = {item.id: item for item in items}
    structured = []
    if latest is not None:
        structured = [
            StructuredChange(source_name=s.source_name, items_new=s.items_new, items_updated=s.items_updated)
            for s in await repo.structured_changes_for_run(session, latest.id)
        ]
    return ChangesResponse(
        since=since,
        latest_success=refresh_brief(latest) if latest else None,
        total=len(rows),
        items=[
            ChangeItem(kind=r.kind, observed_at=r.observed_at, item=by_id[r.row.item.id])  # type: ignore[arg-type]
            for r in rows
            if r.row.item.id in by_id
        ],
        structured=structured,
    )


async def latest_refresh_brief(session: AsyncSession) -> RefreshBrief | None:
    run = await repo.latest_run(session)
    return refresh_brief(run) if run else None


async def list_source_freshness(
    session: AsyncSession, settings: Settings, *, now: datetime | None = None
) -> list[SourceFreshness]:
    clock = now or datetime.now(UTC)
    return [
        source_freshness(s, now=clock, stale_after=settings.news_stale_after_seconds)
        for s in await repo.news_sources(session)
    ]


def disabled_ai_status(settings: Settings) -> AIStatusResponse:
    if settings.llm_provider == "none":
        detail = "Model extraction is disabled (LLM_PROVIDER=none)."
    else:
        detail = "No model provider is configured."
    return AIStatusResponse(
        provider=settings.llm_provider,
        model=settings.ollama_model if settings.llm_provider == "ollama" else None,
        enabled=False,
        reachable=False,
        model_available=False,
        detail=detail,
        runs_locally=settings.llm_provider == "ollama",
    )
