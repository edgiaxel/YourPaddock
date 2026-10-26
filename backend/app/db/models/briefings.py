"""Saved Paddock Pulse briefings. One row per evidence fingerprint."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Text, UniqueConstraint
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
from app.db.enums import BriefingStatus
from app.db.models.stories import Story


class Briefing(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "briefings"

    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    headline: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict] = jsonb_column(empty="{}")
    prompt_version: Mapped[str] = mapped_column(Text, nullable=False)
    model_provider: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    # Set while a model call is in flight. The ready payload stays readable.
    generation_started_at: Mapped[datetime | None] = timestamptz(nullable=True)
    finished_at: Mapped[datetime | None] = timestamptz(nullable=True)

    stories: Mapped[list["BriefingStory"]] = relationship(
        back_populates="briefing", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("fingerprint"),
        enum_check("status", BriefingStatus),
        Index("ix_briefings_status_finished_at", "status", "finished_at"),
    )


class BriefingStory(Base):
    """Stories the saved briefing is allowed to cite."""

    __tablename__ = "briefing_stories"

    briefing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("briefings.id", ondelete="CASCADE"), primary_key=True
    )
    story_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True
    )

    briefing: Mapped[Briefing] = relationship(back_populates="stories")
    story: Mapped[Story] = relationship()
