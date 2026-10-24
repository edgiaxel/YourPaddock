"""Where information comes from: sources, the items they publish, and item versions.

Published material (``SourceItem``/``SourceItemVersion``) is kept separate from
anything AI-derived (see ``claims`` and the ``Story`` summary provenance columns).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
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
from app.db.enums import AccessMethod, SourceType


class Source(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sources"

    # Stable, human-readable key so seeding/adapters can upsert without relying on `name`.
    slug: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    access_method: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    # Source terms record (PROJECT_BRIEF.md section 7, "Source collection policy").
    terms_url: Mapped[str | None] = mapped_column(Text)
    terms_reviewed_at: Mapped[datetime | None] = timestamptz(nullable=True)
    attribution_text: Mapped[str | None] = mapped_column(Text)
    owner: Mapped[str | None] = mapped_column(Text)
    rate_limit_seconds: Mapped[Decimal | None] = mapped_column(Numeric)

    # Source health. A failure is recorded here; it is never "no new items".
    last_attempt_at: Mapped[datetime | None] = timestamptz(nullable=True)
    last_success_at: Mapped[datetime | None] = timestamptz(nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list["SourceItem"]] = relationship(back_populates="source", passive_deletes=True)

    __table_args__ = (
        UniqueConstraint("slug"),
        enum_check("source_type", SourceType),
        enum_check("access_method", AccessMethod),
        CheckConstraint("rate_limit_seconds IS NULL OR rate_limit_seconds >= 0", name="rate_limit_non_negative"),
    )


class SourceItem(UUIDPrimaryKeyMixin, Base):
    """One published article/page/document, identified per source by URL or external ID.

    ``content_hash`` is the hash of the *current* content; history lives in
    ``SourceItemVersion``. Rows are never deleted for provenance: use ``is_available``.
    """

    __tablename__ = "source_items"

    # RESTRICT: removing a source must not silently erase the provenance of its items.
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    external_id: Mapped[str | None] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    author: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = timestamptz(nullable=True)
    first_seen_at: Mapped[datetime] = timestamptz(default_now=True)
    last_seen_at: Mapped[datetime] = timestamptz(default_now=True)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    # Only the amount permitted/needed (excerpt), never a mirrored article by default.
    normalized_text: Mapped[str | None] = mapped_column(Text)
    raw_metadata: Mapped[dict[str, Any]] = jsonb_column(empty="{}")
    item_type: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    source: Mapped[Source] = relationship(back_populates="items")
    versions: Mapped[list["SourceItemVersion"]] = relationship(
        back_populates="source_item",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SourceItemVersion.observed_at",
    )

    __table_args__ = (
        UniqueConstraint("source_id", "canonical_url"),
        # Only enforced when a source supplies a reliable external ID.
        Index(
            "uq_source_items_source_id_external_id",
            "source_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        CheckConstraint("btrim(canonical_url) <> ''", name="canonical_url_not_blank"),
        CheckConstraint("btrim(title) <> ''", name="title_not_blank"),
        CheckConstraint("btrim(content_hash) <> ''", name="content_hash_not_blank"),
        Index("ix_source_items_published_at", "published_at"),
        Index("ix_source_items_first_seen_at", "first_seen_at"),
        Index("ix_source_items_content_hash", "content_hash"),
        Index("ix_source_items_item_type", "item_type"),
    )


class SourceItemVersion(UUIDPrimaryKeyMixin, Base):
    """One distinct content hash observed for an item (unique per item+hash)."""

    __tablename__ = "source_item_versions"

    source_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_items.id", ondelete="CASCADE"), nullable=False
    )
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    observed_at: Mapped[datetime] = timestamptz(default_now=True)
    change_summary: Mapped[str | None] = mapped_column(Text)
    normalized_text: Mapped[str | None] = mapped_column(Text)
    # Named `version_metadata` in Python: `metadata` is reserved by SQLAlchemy's declarative base.
    version_metadata: Mapped[dict[str, Any]] = jsonb_column(empty="{}", name="metadata")

    source_item: Mapped[SourceItem] = relationship(back_populates="versions")

    __table_args__ = (
        UniqueConstraint("source_item_id", "content_hash"),
        CheckConstraint("btrim(content_hash) <> ''", name="content_hash_not_blank"),
        Index("ix_source_item_versions_source_item_id_observed_at", "source_item_id", "observed_at"),
    )
