"""Idempotent persistence of observed source items and their content versions.

Change detection rule: an item is *new* the first time its (source, URL/external id) is seen,
*updated* when its content hash differs from the stored one, and *unchanged* otherwise.
``version_created`` tells the pipeline whether this exact content was ever seen before, which
is what extraction should key on ("do not re-run AI extraction for unchanged content").

Concurrency: inserts use ``ON CONFLICT DO NOTHING`` and existing rows are read ``FOR UPDATE``,
so two simultaneous refreshes of the same item converge on one row and one version per hash.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import and_, desc, literal_column, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SourceItem, SourceItemVersion
from app.schemas.sources import SourceItemUpsert


class ItemOutcome(StrEnum):
    NEW = "new"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


@dataclass(frozen=True)
class ItemUpsertResult:
    item: SourceItem
    outcome: ItemOutcome
    version: SourceItemVersion
    # True only when this content hash had never been recorded for the item.
    version_created: bool


async def upsert_observed_item(session: AsyncSession, data: SourceItemUpsert) -> ItemUpsertResult:
    observed_at = data.observed_at or datetime.now(UTC)
    url = str(data.canonical_url)

    existing = await _find_for_update(session, data, url)
    if existing is None:
        item_id = await _insert_if_absent(session, data, url, observed_at)
        if item_id is not None:
            item = await session.get(SourceItem, item_id, populate_existing=True)
            assert item is not None
            version, created = await _record_version(session, item.id, data, observed_at)
            return ItemUpsertResult(item, ItemOutcome.NEW, version, created)
        # A concurrent transaction inserted it between our SELECT and INSERT.
        existing = await _find_for_update(session, data, url)
        if existing is None:  # pragma: no cover - only reachable if that row was deleted again
            raise RuntimeError("source item vanished during upsert")

    changed = existing.content_hash != data.content_hash
    existing.last_seen_at = max(existing.last_seen_at, observed_at)
    existing.is_available = True
    existing.canonical_url = url
    if data.external_id and existing.external_id is None:
        existing.external_id = data.external_id

    if not changed:
        await session.flush()
        version = await session.scalar(
            select(SourceItemVersion).where(
                SourceItemVersion.source_item_id == existing.id,
                SourceItemVersion.content_hash == existing.content_hash,
            )
        )
        if version is None:
            # Item predates versioning (e.g. inserted by another code path): backfill it.
            version, _ = await _record_version(session, existing.id, data, observed_at)
        return ItemUpsertResult(existing, ItemOutcome.UNCHANGED, version, False)

    existing.content_hash = data.content_hash
    existing.title = data.title
    existing.normalized_text = data.normalized_text
    existing.raw_metadata = data.raw_metadata
    # Keep previously known values when the new observation simply lacks them.
    existing.author = data.author or existing.author
    existing.published_at = data.published_at or existing.published_at
    existing.item_type = data.item_type or existing.item_type
    existing.language = data.language or existing.language
    await session.flush()

    version, created = await _record_version(session, existing.id, data, observed_at)
    return ItemUpsertResult(existing, ItemOutcome.UPDATED, version, created)


async def get_item_by_canonical_url(
    session: AsyncSession, source_id: UUID, canonical_url: str
) -> SourceItem | None:
    return await session.scalar(
        select(SourceItem).where(
            SourceItem.source_id == source_id, SourceItem.canonical_url == canonical_url
        )
    )


async def get_latest_version(session: AsyncSession, source_item_id: UUID) -> SourceItemVersion | None:
    return await _latest_version(session, source_item_id)


async def _find_for_update(
    session: AsyncSession, data: SourceItemUpsert, url: str
) -> SourceItem | None:
    match_url = SourceItem.canonical_url == url
    if data.external_id:
        match = or_(match_url, SourceItem.external_id == data.external_id)
        # Prefer the external-id match if both an id match and a different URL match exist.
        order = desc(SourceItem.external_id == data.external_id)
    else:
        match = match_url
        order = SourceItem.id
    stmt = (
        select(SourceItem)
        .where(and_(SourceItem.source_id == data.source_id, match))
        .order_by(order)
        .limit(1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return await session.scalar(stmt)


async def _insert_if_absent(
    session: AsyncSession, data: SourceItemUpsert, url: str, observed_at: datetime
) -> UUID | None:
    stmt = (
        pg_insert(SourceItem)
        .values(
            source_id=data.source_id,
            external_id=data.external_id,
            canonical_url=url,
            title=data.title,
            author=data.author,
            published_at=data.published_at,
            first_seen_at=observed_at,
            last_seen_at=observed_at,
            content_hash=data.content_hash,
            normalized_text=data.normalized_text,
            raw_metadata=data.raw_metadata,
            item_type=data.item_type,
            language=data.language,
        )
        # No conflict target: covers (source, url) and the partial (source, external_id) index.
        .on_conflict_do_nothing()
        .returning(SourceItem.id)
    )
    return await session.scalar(stmt)


async def _record_version(
    session: AsyncSession, item_id: UUID, data: SourceItemUpsert, observed_at: datetime
) -> tuple[SourceItemVersion, bool]:
    """Insert a version for this hash, or refresh ``observed_at`` if it was seen before."""
    stmt = pg_insert(SourceItemVersion).values(
        source_item_id=item_id,
        content_hash=data.content_hash,
        observed_at=observed_at,
        normalized_text=data.normalized_text,
        version_metadata=data.raw_metadata,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[SourceItemVersion.source_item_id, SourceItemVersion.content_hash],
        set_={"observed_at": stmt.excluded.observed_at},
    ).returning(SourceItemVersion, literal_column("(xmax = 0)").label("inserted"))
    row = (await session.execute(stmt, execution_options={"populate_existing": True})).one()
    return row[0], bool(row.inserted)


async def _latest_version(session: AsyncSession, item_id: UUID) -> SourceItemVersion | None:
    return await session.scalar(
        select(SourceItemVersion)
        .where(SourceItemVersion.source_item_id == item_id)
        .order_by(SourceItemVersion.observed_at.desc(), SourceItemVersion.id)
        .limit(1)
    )
