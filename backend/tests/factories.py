"""Small builders for test rows. Every value is obviously fake test data."""

import itertools
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import AccessMethod, SourceType, StoryCategory
from app.db.models import Source, SourceItem, Story
from app.schemas.sources import SourceItemUpsert

_counter = itertools.count(1)

T0 = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def n() -> int:
    return next(_counter)


async def make_source(session: AsyncSession, **overrides) -> Source:
    i = n()
    values = {
        "slug": f"test-source-{i}",
        "name": f"Test Source {i}",
        "base_url": f"https://source-{i}.example.test",
        "source_type": SourceType.EDITORIAL.value,
        "access_method": AccessMethod.RSS.value,
    } | overrides
    source = Source(**values)
    session.add(source)
    await session.flush()
    return source


async def make_item(session: AsyncSession, source: Source, **overrides) -> SourceItem:
    i = n()
    values = {
        "source_id": source.id,
        "canonical_url": f"https://source.example.test/articles/{i}",
        "title": f"Article {i}",
        "content_hash": f"hash-{i}",
    } | overrides
    item = SourceItem(**values)
    session.add(item)
    await session.flush()
    return item


async def make_story(session: AsyncSession, **overrides) -> Story:
    i = n()
    values = {
        "slug": f"test-story-{i}",
        "title": f"Story {i}",
        "category": StoryCategory.TECHNICAL.value,
    } | overrides
    story = Story(**values)
    session.add(story)
    await session.flush()
    return story


def item_upsert(source_id: UUID, **overrides) -> SourceItemUpsert:
    values = {
        "source_id": source_id,
        "canonical_url": "https://source.example.test/articles/front-wing",
        "title": "Front wing update",
        "content_hash": "hash-v1",
        "observed_at": T0,
    } | overrides
    return SourceItemUpsert(**values)
