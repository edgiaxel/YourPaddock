import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Claim
from app.schemas.stories import ClaimCreate

_WHITESPACE = re.compile(r"\s+")


def compute_claim_hash(claim_text: str) -> str:
    """sha256 of whitespace-collapsed, case-folded text: trivially reworded repeats collapse."""
    normalized = _WHITESPACE.sub(" ", claim_text).strip().casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ClaimInsertResult:
    inserted: int
    skipped: int


async def add_claims(session: AsyncSession, claims: Sequence[ClaimCreate]) -> ClaimInsertResult:
    """Insert claims; ones already stored for the same item (same text) are skipped.

    Safe to call twice with the same extraction output, or from concurrent runs.
    """
    if not claims:
        return ClaimInsertResult(0, 0)

    rows = [
        claim.model_dump(mode="python") | {"claim_hash": compute_claim_hash(claim.claim_text)}
        for claim in claims
    ]
    stmt = (
        pg_insert(Claim)
        .values(rows)
        .on_conflict_do_nothing(index_elements=[Claim.source_item_id, Claim.claim_hash])
        .returning(Claim.id)
    )
    inserted = len((await session.scalars(stmt)).all())
    return ClaimInsertResult(inserted=inserted, skipped=len(rows) - inserted)


async def list_claims_for_item(session: AsyncSession, source_item_id: UUID) -> Sequence[Claim]:
    stmt = (
        select(Claim)
        .where(Claim.source_item_id == source_item_id)
        .order_by(Claim.created_at, Claim.id)
    )
    return (await session.scalars(stmt)).all()


async def list_claims_for_story(session: AsyncSession, story_id: UUID) -> Sequence[Claim]:
    stmt = select(Claim).where(Claim.story_id == story_id).order_by(Claim.created_at, Claim.id)
    return (await session.scalars(stmt)).all()
