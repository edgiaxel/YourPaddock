import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.db.enums import ClaimType, StoryCategory, StoryItemRelationship, StoryStatus
from app.schemas.common import NonBlankStr, ReadModel, UTCDatetime


class StoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=120)
    title: NonBlankStr
    summary: str | None = None
    # Set all three together when `summary` was model-generated; leave unset otherwise.
    summary_model_provider: str | None = None
    summary_model_name: str | None = None
    summary_prompt_version: str | None = None
    category: StoryCategory
    status: StoryStatus = StoryStatus.DEVELOPING
    importance: int = Field(default=3, ge=1, le=5)
    first_published_at: UTCDatetime | None = None
    last_updated_at: UTCDatetime | None = None


class StoryRead(ReadModel):
    id: uuid.UUID
    slug: str
    title: str
    summary: str | None
    summary_model_provider: str | None
    summary_model_name: str | None
    summarized_at: UTCDatetime | None
    category: StoryCategory
    status: StoryStatus
    importance: int
    first_published_at: UTCDatetime | None
    last_updated_at: UTCDatetime


class ClaimCreate(BaseModel):
    """A model-extracted claim, always tied to the source item it came from."""

    model_config = ConfigDict(extra="forbid")

    source_item_id: uuid.UUID
    source_item_version_id: uuid.UUID | None = None
    story_id: uuid.UUID | None = None
    claim_text: NonBlankStr
    claim_type: ClaimType
    confidence: Decimal | None = Field(default=None, ge=0, le=1)
    evidence_excerpt: str | None = None
    entity_refs: list[dict[str, Any]] = Field(default_factory=list)
    model_provider: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None


class ClaimRead(ReadModel):
    id: uuid.UUID
    source_item_id: uuid.UUID
    story_id: uuid.UUID | None
    claim_text: str
    claim_type: ClaimType
    confidence: Decimal | None
    evidence_excerpt: str | None
    model_provider: str | None
    model_name: str | None
    prompt_version: str | None
    created_at: UTCDatetime


class StoryItemLink(BaseModel):
    story_id: uuid.UUID
    source_item_id: uuid.UUID
    relationship: StoryItemRelationship = StoryItemRelationship.SUPPORTS
