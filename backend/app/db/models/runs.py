"""Refresh runs and Ask Paddock investigations (with their evidence links)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, UUIDPrimaryKeyMixin, enum_check, jsonb_column, timestamptz
from app.db.enums import ErrorKind, InvestigationStatus, RefreshStatus, RefreshTrigger, SourceRunStatus
from app.db.models.sources import Source, SourceItem
from app.db.models.stories import Claim, Story


class RefreshRun(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "refresh_runs"

    trigger_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = timestamptz(default_now=True)
    finished_at: Mapped[datetime | None] = timestamptz(nullable=True)
    sources_attempted: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_discovered: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_new: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_updated: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_skipped: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # Per-source failures: [{"source_slug": ..., "error": ...}]. Messages must be safe to expose.
    errors: Mapped[list[dict[str, Any]]] = jsonb_column(empty="[]")
    summary: Mapped[str | None] = mapped_column(Text)
    # Progress of the run, polled by the UI: fetching -> analysing -> done.
    phase: Mapped[str | None] = mapped_column(Text)
    # Item processing after ingestion (labels, entities, story grouping, model extraction).
    items_processed: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_extracted: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    extraction_failures: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    extraction_pending: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # Safe message when the model step could not run (e.g. provider unreachable).
    analysis_error: Mapped[str | None] = mapped_column(Text)

    source_results: Mapped[list["RefreshRunSource"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True,
        order_by="RefreshRunSource.started_at",
    )

    __table_args__ = (
        enum_check("trigger_type", RefreshTrigger),
        enum_check("status", RefreshStatus),
        CheckConstraint(
            "sources_attempted >= 0 AND items_discovered >= 0 AND items_new >= 0 "
            "AND items_updated >= 0 AND items_skipped >= 0",
            name="counts_non_negative",
        ),
        CheckConstraint("finished_at IS NULL OR finished_at >= started_at", name="finished_after_started"),
        CheckConstraint("phase IS NULL OR phase IN ('fetching', 'analysing', 'done')", name="phase"),
        CheckConstraint(
            "items_processed >= 0 AND items_extracted >= 0 AND extraction_failures >= 0 "
            "AND extraction_pending >= 0",
            name="analysis_counts_non_negative",
        ),
        CheckConstraint(
            "status IN ('queued', 'running') OR finished_at IS NOT NULL",
            name="terminal_status_has_finished_at",
        ),
        Index("ix_refresh_runs_started_at", "started_at"),
        Index("ix_refresh_runs_status", "status"),
    )


class RefreshRunSource(UUIDPrimaryKeyMixin, Base):
    """What happened when ONE source was checked in ONE refresh run.

    Separates the cases a single run-level status cannot: a failed check (``failed``), a
    successful check that returned nothing (``empty``), one that found nothing new
    (``no_changes``), and one that stored only part of the data (``partial``).
    """

    __tablename__ = "refresh_run_sources"

    refresh_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("refresh_runs.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = timestamptz(default_now=True)
    finished_at: Mapped[datetime] = timestamptz(default_now=True)
    requests_made: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_discovered: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_new: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_updated: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    items_unchanged: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # Present but unusable records that were dropped (never persisted).
    items_invalid: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_kind: Mapped[str | None] = mapped_column(Text)
    # Safe to expose: built from failure kind/host/status, never from raw exception text.
    error_message: Mapped[str | None] = mapped_column(Text)
    warnings: Mapped[list[str]] = jsonb_column(empty="[]")

    run: Mapped[RefreshRun] = relationship(back_populates="source_results")
    source: Mapped[Source] = relationship()

    __table_args__ = (
        UniqueConstraint("refresh_run_id", "source_id"),
        enum_check("status", SourceRunStatus),
        CheckConstraint(
            "error_kind IS NULL OR error_kind IN ("
            + ", ".join(f"'{k.value}'" for k in ErrorKind)
            + ")",
            name="error_kind",
        ),
        CheckConstraint(
            "items_discovered >= 0 AND items_new >= 0 AND items_updated >= 0 "
            "AND items_unchanged >= 0 AND items_invalid >= 0 AND requests_made >= 0",
            name="counts_non_negative",
        ),
        # A failed or partial check must say why; a clean one must not carry an error.
        CheckConstraint(
            "(status IN ('failed', 'partial')) = (error_message IS NOT NULL)",
            name="error_message_iff_failed_or_partial",
        ),
        CheckConstraint("finished_at >= started_at", name="finished_after_started"),
        Index("ix_refresh_run_sources_source_id_started_at", "source_id", "started_at"),
    )


class Investigation(UUIDPrimaryKeyMixin, Base):
    """A stored Ask Paddock question and its answer. Answer text is model output."""

    __tablename__ = "investigations"

    question: Mapped[str] = mapped_column(Text, nullable=False)
    story_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stories.id", ondelete="SET NULL")
    )
    # Follow-up questions point at the investigation they continue.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigations.id", ondelete="SET NULL")
    )
    answer_markdown: Mapped[str | None] = mapped_column(Text)
    # Validated structure only: facts, inferences, unresolved, latency. Never the raw prompt.
    answer_payload: Mapped[dict[str, Any]] = jsonb_column(empty="{}")
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=InvestigationStatus.RUNNING.value
    )
    model_provider: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = timestamptz(default_now=True)
    finished_at: Mapped[datetime | None] = timestamptz(nullable=True)
    error: Mapped[str | None] = mapped_column(Text)

    story: Mapped[Story | None] = relationship()
    evidence: Mapped[list["InvestigationEvidence"]] = relationship(
        back_populates="investigation", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("btrim(question) <> ''", name="question_not_blank"),
        enum_check("status", InvestigationStatus),
        Index("ix_investigations_created_at", "created_at"),
        Index("ix_investigations_story_id", "story_id"),
        Index("ix_investigations_parent_id", "parent_id"),
    )


class InvestigationEvidence(Base):
    """The bounded evidence pack of an investigation.

    A model-generated citation label must resolve to exactly one row here; the composite
    primary key makes labels unique per investigation, and a source item appears once.
    """

    __tablename__ = "investigation_evidence"

    investigation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigations.id", ondelete="CASCADE"), primary_key=True
    )
    citation_label: Mapped[str] = mapped_column(Text, primary_key=True)
    # RESTRICT: items cited by a stored answer must not disappear (mark them unavailable instead).
    source_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_items.id", ondelete="RESTRICT"), nullable=False
    )
    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("claims.id", ondelete="SET NULL")
    )
    relevance_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    used_in_answer: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    investigation: Mapped[Investigation] = relationship(back_populates="evidence")
    source_item: Mapped[SourceItem] = relationship()
    claim: Mapped[Claim | None] = relationship()

    __table_args__ = (
        UniqueConstraint("investigation_id", "source_item_id"),
        CheckConstraint("btrim(citation_label) <> ''", name="citation_label_not_blank"),
        Index("ix_investigation_evidence_source_item_id", "source_item_id"),
        Index("ix_investigation_evidence_claim_id", "claim_id"),
    )
