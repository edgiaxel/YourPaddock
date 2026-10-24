"""Stories (groups of source items about one development) and extracted claims."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import (
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    enum_check,
    jsonb_column,
    timestamptz,
)
from app.db.enums import ClaimType, StoryCategory, StoryItemRelationship, StoryStatus
from app.db.models.sources import SourceItem, SourceItemVersion


class Story(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stories"

    slug: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    # `summary` is an interpretation (deterministic or AI). The summary_* columns record
    # who produced it; all NULL means it was not model-generated.
    summary: Mapped[str | None] = mapped_column(Text)
    summary_model_provider: Mapped[str | None] = mapped_column(Text)
    summary_model_name: Mapped[str | None] = mapped_column(Text)
    summary_prompt_version: Mapped[str | None] = mapped_column(Text)
    summarized_at: Mapped[datetime | None] = timestamptz(nullable=True)

    category: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=StoryStatus.DEVELOPING.value
    )
    importance: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("3"))
    first_published_at: Mapped[datetime | None] = timestamptz(nullable=True)
    last_updated_at: Mapped[datetime] = timestamptz(default_now=True)

    story_items: Mapped[list["StoryItem"]] = relationship(
        back_populates="story", cascade="all, delete-orphan", passive_deletes=True
    )
    claims: Mapped[list["Claim"]] = relationship(back_populates="story", passive_deletes=True)

    __table_args__ = (
        UniqueConstraint("slug"),
        CheckConstraint("btrim(slug) <> ''", name="slug_not_blank"),
        CheckConstraint("btrim(title) <> ''", name="title_not_blank"),
        enum_check("category", StoryCategory),
        enum_check("status", StoryStatus),
        CheckConstraint("importance BETWEEN 1 AND 5", name="importance_range"),
        Index("ix_stories_last_updated_at", "last_updated_at"),
        Index("ix_stories_category", "category"),
        Index("ix_stories_importance_last_updated_at", "importance", "last_updated_at"),
    )


class StoryItem(Base):
    """Association between a story and a source item, with the nature of the link."""

    __tablename__ = "story_items"

    story_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True
    )
    source_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_items.id", ondelete="CASCADE"), primary_key=True
    )
    relationship_type: Mapped[str] = mapped_column(
        "relationship", Text, nullable=False, server_default=StoryItemRelationship.SUPPORTS.value
    )
    linked_at: Mapped[datetime] = timestamptz(default_now=True)
    # Why the grouping step put this item in the story (e.g. "near_duplicate_headline") and
    # the similarity score it used; NULL for the item that started the story.
    link_reason: Mapped[str | None] = mapped_column(Text)
    link_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))

    story: Mapped[Story] = relationship(back_populates="story_items")
    source_item: Mapped[SourceItem] = relationship()

    __table_args__ = (
        enum_check("relationship", StoryItemRelationship, name="relationship"),
        # Reverse lookup: which stories mention this item.
        Index("ix_story_items_source_item_id", "source_item_id"),
    )


class Claim(UUIDPrimaryKeyMixin, Base):
    """A statement extracted from a source item by a model: AI-derived, never ground truth.

    ``claim_type`` records how the source presents the statement (fact/analysis/rumour/...);
    it does not mean the claim was independently verified.
    """

    __tablename__ = "claims"

    source_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_items.id", ondelete="CASCADE"), nullable=False
    )
    # Which content version the claim was extracted from; lets the pipeline skip re-extraction.
    source_item_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_item_versions.id", ondelete="SET NULL")
    )
    story_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stories.id", ondelete="SET NULL")
    )
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    # sha256 of whitespace/case-normalised text; makes repeated extraction idempotent.
    claim_hash: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(Text, nullable=False)
    # 0-1 model-reported score, not a calibrated probability.
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    evidence_excerpt: Mapped[str | None] = mapped_column(Text)
    entity_refs: Mapped[list[dict[str, Any]]] = jsonb_column(empty="[]")
    model_provider: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = timestamptz(default_now=True)

    source_item: Mapped[SourceItem] = relationship()
    source_item_version: Mapped[SourceItemVersion | None] = relationship()
    story: Mapped[Story | None] = relationship(back_populates="claims")

    __table_args__ = (
        UniqueConstraint("source_item_id", "claim_hash"),
        CheckConstraint("btrim(claim_text) <> ''", name="claim_text_not_blank"),
        enum_check("claim_type", ClaimType),
        CheckConstraint("confidence IS NULL OR confidence BETWEEN 0 AND 1", name="confidence_range"),
        Index("ix_claims_story_id", "story_id"),
        Index("ix_claims_claim_type", "claim_type"),
        Index("ix_claims_source_item_version_id", "source_item_version_id"),
    )
