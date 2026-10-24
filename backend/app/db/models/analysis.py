"""Per-item processing results: reporting label, category, model extraction, and entity links.

Everything here is derived from a ``SourceItem``; the published material itself stays in
``source_items``/``source_item_versions``. Model-written fields carry provider/model/prompt
provenance so they are never confused with publisher text.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, SmallInteger, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_check, jsonb_column, timestamptz
from app.db.enums import EntityMethod, EntityType, ExtractionStatus, ReportLabel, StoryCategory
from app.db.models.sources import SourceItem, SourceItemVersion


class ItemExtraction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Processing result for ONE content version of an item.

    Unique per (item, content_hash): unchanged content is never re-processed, and a new
    version gets a fresh row. Join on ``source_items.content_hash`` for the current one.
    """

    __tablename__ = "item_extractions"

    source_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_items.id", ondelete="CASCADE"), nullable=False
    )
    source_item_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_item_versions.id", ondelete="CASCADE"), nullable=False
    )
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))

    # Decided by code (classification rules), optionally informed by the model's reading.
    label: Mapped[str] = mapped_column(Text, nullable=False)
    label_basis: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    category_from_model: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    importance: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    # Model output (NULL until a model extraction succeeds).
    summary: Mapped[str | None] = mapped_column(Text)
    model_reporting: Mapped[str | None] = mapped_column(Text)
    model_importance: Mapped[int | None] = mapped_column(SmallInteger)
    uncertainties: Mapped[list[str]] = jsonb_column(empty="[]")
    model_provider: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    extracted_at: Mapped[datetime | None] = timestamptz(nullable=True)
    # Safe, short message (never raw model output or exception text).
    error: Mapped[str | None] = mapped_column(Text)
    # Validation bookkeeping, e.g. {"dropped_claims": 1, "dropped_entities": 0}.
    validation: Mapped[dict[str, Any]] = jsonb_column(empty="{}")

    source_item: Mapped[SourceItem] = relationship()
    source_item_version: Mapped[SourceItemVersion] = relationship()

    __table_args__ = (
        UniqueConstraint("source_item_id", "content_hash"),
        UniqueConstraint("source_item_version_id"),
        enum_check("status", ExtractionStatus),
        enum_check("label", ReportLabel),
        enum_check("category", StoryCategory),
        CheckConstraint("importance BETWEEN 1 AND 5", name="importance_range"),
        CheckConstraint(
            "model_importance IS NULL OR model_importance BETWEEN 1 AND 5", name="model_importance_range"
        ),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        CheckConstraint("btrim(label_basis) <> ''", name="label_basis_not_blank"),
        # A completed extraction must say which model produced it.
        CheckConstraint(
            "status <> 'completed' OR (model_provider IS NOT NULL AND model_name IS NOT NULL "
            "AND prompt_version IS NOT NULL AND extracted_at IS NOT NULL)",
            name="completed_has_provenance",
        ),
        Index("ix_item_extractions_status", "status"),
        Index("ix_item_extractions_label", "label"),
    )


class ItemEntity(Base):
    """A driver/constructor/race/regulation an item is about, resolved by code.

    ``entity_key`` is the structured record's stable key: driver/constructor ``external_id``,
    race UUID, or a regulation slug. Only names actually present in the item text are linked.
    """

    __tablename__ = "item_entities"

    source_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_items.id", ondelete="CASCADE"), primary_key=True
    )
    entity_type: Mapped[str] = mapped_column(Text, primary_key=True)
    entity_key: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = timestamptz(default_now=True)

    __table_args__ = (
        enum_check("entity_type", EntityType),
        enum_check("method", EntityMethod),
        CheckConstraint("btrim(entity_key) <> ''", name="entity_key_not_blank"),
        Index("ix_item_entities_type_key", "entity_type", "entity_key"),
    )
