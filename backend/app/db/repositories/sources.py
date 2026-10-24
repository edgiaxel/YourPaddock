from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Source
from app.schemas.sources import SourceUpsert

MAX_ERROR_LENGTH = 500

# Registry metadata owned by configuration. Health fields are deliberately excluded so
# re-seeding the registry never wipes last_success_at/last_error.
_REGISTRY_FIELDS = (
    "name",
    "base_url",
    "source_type",
    "access_method",
    "enabled",
    "terms_url",
    "terms_reviewed_at",
    "attribution_text",
    "owner",
    "rate_limit_seconds",
)


async def upsert_source(
    session: AsyncSession, data: SourceUpsert, *, update_enabled: bool = True
) -> Source:
    """Insert or update a source by ``slug``. Idempotent; preserves health fields.

    ``update_enabled=False`` keeps an operator's existing enabled/disabled choice (used when the
    code registry is synced automatically before a refresh).
    """
    values = data.model_dump(mode="python")
    values["base_url"] = str(data.base_url)
    values["terms_url"] = str(data.terms_url) if data.terms_url else None

    stmt = pg_insert(Source).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Source.slug],
        set_={
            field: stmt.excluded[field]
            for field in _REGISTRY_FIELDS
            if update_enabled or field != "enabled"
        }
        | {"updated_at": datetime.now(UTC)},
    ).returning(Source)
    result = await session.scalars(stmt, execution_options={"populate_existing": True})
    return result.one()


async def get_source_by_slug(session: AsyncSession, slug: str) -> Source | None:
    return await session.scalar(select(Source).where(Source.slug == slug))


async def get_source_by_id(session: AsyncSession, source_id: UUID) -> Source | None:
    return await session.get(Source, source_id)


async def list_sources(session: AsyncSession, *, enabled_only: bool = False) -> Sequence[Source]:
    stmt = select(Source).order_by(Source.name, Source.slug)
    if enabled_only:
        stmt = stmt.where(Source.enabled.is_(True))
    return (await session.scalars(stmt)).all()


async def record_source_success(
    session: AsyncSession, source_id: UUID, *, at: datetime | None = None
) -> None:
    at = at or datetime.now(UTC)
    await session.execute(
        update(Source)
        .where(Source.id == source_id)
        .values(last_attempt_at=at, last_success_at=at, last_error=None)
    )


async def record_source_failure(
    session: AsyncSession, source_id: UUID, error: str, *, at: datetime | None = None
) -> None:
    """Record a failed fetch. ``last_success_at`` is kept so staleness stays visible."""
    await session.execute(
        update(Source)
        .where(Source.id == source_id)
        .values(
            last_attempt_at=at or datetime.now(UTC),
            last_error=error[:MAX_ERROR_LENGTH],
        )
    )
