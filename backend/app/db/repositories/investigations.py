"""Persistence and candidate search for Ask Paddock investigations."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Claim, Investigation, InvestigationEvidence, ItemEntity, Source, SourceItem, StoryItem
from app.db.repositories.analysis import EVENT_AT, NEWS_SOURCE
from app.db.repositories.news import _ilike_pattern

MAX_CANDIDATES = 40


async def search_item_ids(
    session: AsyncSession,
    *,
    tokens: list[str],
    phrases: list[str] | None = None,
    entity_pairs: list[tuple[str, str]],
    story_id: UUID | None,
    prior_ids: list[UUID],
    limit: int = MAX_CANDIDATES,
) -> list[UUID]:
    """News items that share tokens, entities, a story, or a previous investigation. Newest first."""
    filters = []
    if story_id is not None:
        filters.append(
            exists(
                select(1).where(
                    StoryItem.story_id == story_id,
                    StoryItem.source_item_id == SourceItem.id,
                )
            )
        )
    if prior_ids:
        filters.append(SourceItem.id.in_(prior_ids))
    for phrase in (phrases or [])[:4]:
        pattern = _ilike_pattern(phrase)
        filters.append(SourceItem.title.ilike(pattern, escape="\\"))
        filters.append(SourceItem.normalized_text.ilike(pattern, escape="\\"))
        filters.append(SourceItem.raw_metadata["article_text"].astext.ilike(pattern, escape="\\"))
    for token in tokens[:8]:
        pattern = _ilike_pattern(token)
        filters.append(SourceItem.title.ilike(pattern, escape="\\"))
        filters.append(SourceItem.normalized_text.ilike(pattern, escape="\\"))
        filters.append(SourceItem.raw_metadata["article_text"].astext.ilike(pattern, escape="\\"))
        filters.append(
            exists(
                select(1).where(
                    Claim.source_item_id == SourceItem.id,
                    Claim.claim_text.ilike(pattern, escape="\\"),
                )
            )
        )
    for entity_type, key in entity_pairs[:8]:
        filters.append(
            exists(
                select(1).where(
                    ItemEntity.source_item_id == SourceItem.id,
                    ItemEntity.entity_type == entity_type,
                    ItemEntity.entity_key == key,
                )
            )
        )
    stmt = (
        select(SourceItem.id)
        .join(Source, Source.id == SourceItem.source_id)
        .where(SourceItem.is_available.is_(True), NEWS_SOURCE)
        .order_by(EVENT_AT.desc(), SourceItem.id.desc())
        .limit(limit)
    )
    if filters:
        stmt = stmt.where(or_(*filters))
    elif not tokens and story_id is None and not prior_ids:
        stmt = stmt.limit(8)
    return list((await session.scalars(stmt)).all())


async def story_ids_for_items(session: AsyncSession, item_ids: list[UUID]) -> dict[UUID, UUID]:
    if not item_ids:
        return {}
    rows = await session.execute(
        select(StoryItem.source_item_id, StoryItem.story_id)
        .where(StoryItem.source_item_id.in_(item_ids))
        .order_by(StoryItem.linked_at, StoryItem.story_id)
    )
    out: dict[UUID, UUID] = {}
    for item_id, story_id in rows.all():
        out.setdefault(item_id, story_id)
    return out


async def entity_pairs_for_items(session: AsyncSession, item_ids: list[UUID]) -> dict[UUID, set[tuple[str, str]]]:
    if not item_ids:
        return {}
    rows = await session.execute(
        select(ItemEntity.source_item_id, ItemEntity.entity_type, ItemEntity.entity_key)
        .where(ItemEntity.source_item_id.in_(item_ids))
    )
    out: dict[UUID, set[tuple[str, str]]] = {}
    for item_id, entity_type, key in rows.all():
        out.setdefault(item_id, set()).add((entity_type, key))
    return out


async def add_investigation(
    session: AsyncSession,
    *,
    question: str,
    story_id: UUID | None,
    parent_id: UUID | None,
) -> Investigation:
    row = Investigation(question=question, story_id=story_id, parent_id=parent_id, status="running")
    session.add(row)
    await session.flush()
    return row


async def get_investigation(session: AsyncSession, investigation_id: UUID) -> Investigation | None:
    return await session.get(Investigation, investigation_id)


async def evidence_item_ids(session: AsyncSession, investigation_id: UUID) -> list[UUID]:
    rows = await session.scalars(
        select(InvestigationEvidence.source_item_id).where(
            InvestigationEvidence.investigation_id == investigation_id
        )
    )
    return list(rows.all())


async def replace_evidence(
    session: AsyncSession,
    investigation_id: UUID,
    rows: list[dict],
) -> None:
    for row in rows:
        session.add(InvestigationEvidence(investigation_id=investigation_id, **row))
    await session.flush()


async def list_evidence(session: AsyncSession, investigation_id: UUID) -> list[InvestigationEvidence]:
    return list(
        (
            await session.scalars(
                select(InvestigationEvidence)
                .where(InvestigationEvidence.investigation_id == investigation_id)
                .order_by(InvestigationEvidence.citation_label)
            )
        ).all()
    )


def stamp(
    row: Investigation,
    *,
    status: str,
    answer: str | None,
    payload: dict,
    provider: str | None,
    model: str | None,
    prompt_version: str | None,
    error: str | None,
    finished_at: datetime,
) -> None:
    row.status = status
    row.answer_markdown = answer
    row.answer_payload = payload
    row.model_provider = provider
    row.model_name = model
    row.prompt_version = prompt_version
    row.error = error[:300] if error else None
    row.finished_at = finished_at
