from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import literal_column, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.enums import StoryItemRelationship
from app.db.models import SourceItem, Story, StoryItem
from app.schemas.stories import StoryCreate


async def create_story(session: AsyncSession, data: StoryCreate) -> Story:
    """Insert a story. Raises ``IntegrityError`` if the slug is already taken."""
    values = data.model_dump(exclude_none=True)
    values.setdefault("last_updated_at", datetime.now(UTC))
    story = Story(**values)
    session.add(story)
    await session.flush()
    return story


async def get_story_by_slug(session: AsyncSession, slug: str) -> Story | None:
    return await session.scalar(select(Story).where(Story.slug == slug))


async def list_recent_stories(
    session: AsyncSession, *, limit: int = 20, min_importance: int = 1
) -> Sequence[Story]:
    """Most important, then most recently updated; ``id`` makes ordering deterministic."""
    stmt = (
        select(Story)
        .where(Story.importance >= min_importance)
        .order_by(Story.last_updated_at.desc(), Story.importance.desc(), Story.id)
        .limit(limit)
    )
    return (await session.scalars(stmt)).all()


async def link_item(
    session: AsyncSession,
    story_id: UUID,
    source_item_id: UUID,
    relationship: StoryItemRelationship = StoryItemRelationship.SUPPORTS,
) -> bool:
    """Link an item to a story. Idempotent; returns True only when the link is new.

    Re-linking with a different relationship updates it (latest classification wins).
    """
    stmt = pg_insert(StoryItem).values(
        story_id=story_id, source_item_id=source_item_id, relationship_type=relationship.value
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[StoryItem.story_id, StoryItem.source_item_id],
        # Column key is the DB name ("relationship"); the ORM attribute is `relationship_type`.
        set_={"relationship": stmt.excluded["relationship"]},
    ).returning(literal_column("(xmax = 0)"))
    return bool(await session.scalar(stmt))


async def get_story_timeline(session: AsyncSession, story_id: UUID) -> Sequence[StoryItem]:
    """Story links with items, ordered by ``published_at`` (unknown dates last), deterministically."""
    stmt = (
        select(StoryItem)
        .join(SourceItem, SourceItem.id == StoryItem.source_item_id)
        .where(StoryItem.story_id == story_id)
        .options(selectinload(StoryItem.source_item))
        .order_by(
            SourceItem.published_at.asc().nulls_last(),
            SourceItem.first_seen_at.asc(),
            SourceItem.id,
        )
    )
    return (await session.scalars(stmt)).all()
