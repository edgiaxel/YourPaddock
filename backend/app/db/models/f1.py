"""Structured F1 data: seasons, circuits, races, sessions, drivers, constructors, results, standings.

Kept separate from editorial ``source_items``: structured data and news have different
provenance. Rows that come from an external feed carry ``source_id`` + ``fetched_at`` so the
UI can show where data came from and how fresh it is. Natural keys (season/round/driver/...)
carry unique constraints so refreshes can upsert idempotently.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_check, timestamptz
from app.db.enums import RaceStatus, SessionStatus, SessionType


class ExternalProvenanceMixin:
    """Which source supplied the row and when it was last fetched from it."""

    @declared_attr
    def source_id(cls) -> Mapped[uuid.UUID | None]:
        return mapped_column(
            Uuid(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL"), nullable=True
        )

    @declared_attr
    def fetched_at(cls) -> Mapped[datetime | None]:
        return timestamptz(nullable=True)


class Season(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "seasons"

    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    races: Mapped[list["Race"]] = relationship(back_populates="season", order_by="Race.round_number")

    __table_args__ = (
        UniqueConstraint("year"),
        CheckConstraint("year BETWEEN 1950 AND 2200", name="year_range"),
    )


class Circuit(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "circuits"

    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    locality: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))

    __table_args__ = (
        UniqueConstraint("external_id"),
        CheckConstraint("latitude IS NULL OR latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude IS NULL OR longitude BETWEEN -180 AND 180", name="longitude_range"),
    )


class Constructor(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "constructors"

    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    nationality: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (UniqueConstraint("external_id"),)


class Driver(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "drivers"

    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str | None] = mapped_column(Text)
    given_name: Mapped[str] = mapped_column(Text, nullable=False)
    family_name: Mapped[str] = mapped_column(Text, nullable=False)
    nationality: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("external_id"),
        CheckConstraint("code IS NULL OR char_length(code) = 3", name="code_length"),
    )


class Race(UUIDPrimaryKeyMixin, TimestampMixin, ExternalProvenanceMixin, Base):
    __tablename__ = "races"

    season_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False
    )
    circuit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("circuits.id", ondelete="SET NULL")
    )
    external_id: Mapped[str | None] = mapped_column(Text)
    round_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # Calendar date only. Session start times, when reliably known, live in race_sessions.
    race_date: Mapped[date] = mapped_column(Date, nullable=False)
    official_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=RaceStatus.SCHEDULED.value)

    season: Mapped[Season] = relationship(back_populates="races")
    circuit: Mapped[Circuit | None] = relationship()
    sessions: Mapped[list["RaceSession"]] = relationship(
        back_populates="race", cascade="all, delete-orphan", passive_deletes=True,
        order_by="RaceSession.starts_at",
    )
    results: Mapped[list["RaceResult"]] = relationship(
        back_populates="race", cascade="all, delete-orphan", passive_deletes=True,
        order_by="RaceResult.position",
    )

    __table_args__ = (
        UniqueConstraint("season_id", "round_number"),
        UniqueConstraint("season_id", "external_id"),
        CheckConstraint("round_number >= 1", name="round_number_positive"),
        enum_check("status", RaceStatus),
        Index("ix_races_race_date", "race_date"),
        Index("ix_races_circuit_id", "circuit_id"),
    )


class RaceSession(UUIDPrimaryKeyMixin, TimestampMixin, ExternalProvenanceMixin, Base):
    __tablename__ = "race_sessions"

    race_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False
    )
    session_type: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[datetime] = timestamptz()
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=SessionStatus.SCHEDULED.value
    )

    race: Mapped[Race] = relationship(back_populates="sessions")

    __table_args__ = (
        UniqueConstraint("race_id", "session_type"),
        enum_check("session_type", SessionType),
        enum_check("status", SessionStatus),
        Index("ix_race_sessions_starts_at", "starts_at"),
    )


class RaceResult(UUIDPrimaryKeyMixin, ExternalProvenanceMixin, Base):
    """Grand Prix race result (sprint results are not modelled yet)."""

    __tablename__ = "race_results"

    race_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False
    )
    driver_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("drivers.id", ondelete="RESTRICT"), nullable=False
    )
    constructor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("constructors.id", ondelete="RESTRICT"), nullable=False
    )
    # NULL for unclassified entries when a feed provides no numeric position.
    position: Mapped[int | None] = mapped_column(SmallInteger)
    # Values as published by the data source. Never calculated by a model.
    points: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, server_default="0")
    status: Mapped[str | None] = mapped_column(Text)
    grid_position: Mapped[int | None] = mapped_column(SmallInteger)
    laps: Mapped[int | None] = mapped_column(Integer)

    race: Mapped[Race] = relationship(back_populates="results")
    driver: Mapped[Driver] = relationship()
    constructor: Mapped[Constructor] = relationship()

    __table_args__ = (
        UniqueConstraint("race_id", "driver_id"),
        CheckConstraint("position IS NULL OR position >= 1", name="position_positive"),
        CheckConstraint("points >= 0", name="points_non_negative"),
        CheckConstraint("grid_position IS NULL OR grid_position >= 0", name="grid_position_non_negative"),
        CheckConstraint("laps IS NULL OR laps >= 0", name="laps_non_negative"),
        Index("ix_race_results_driver_id", "driver_id"),
        Index("ix_race_results_constructor_id", "constructor_id"),
    )


class DriverStanding(UUIDPrimaryKeyMixin, ExternalProvenanceMixin, Base):
    """Drivers' championship standing as published after a given race."""

    __tablename__ = "driver_standings"

    race_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False
    )
    driver_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("drivers.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    points: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    wins: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")

    race: Mapped[Race] = relationship()
    driver: Mapped[Driver] = relationship()

    __table_args__ = (
        UniqueConstraint("race_id", "driver_id"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("points >= 0", name="points_non_negative"),
        CheckConstraint("wins >= 0", name="wins_non_negative"),
        Index("ix_driver_standings_driver_id", "driver_id"),
    )


class ConstructorStanding(UUIDPrimaryKeyMixin, ExternalProvenanceMixin, Base):
    """Constructors' championship standing as published after a given race."""

    __tablename__ = "constructor_standings"

    race_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False
    )
    constructor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("constructors.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    points: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    wins: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")

    race: Mapped[Race] = relationship()
    constructor: Mapped[Constructor] = relationship()

    __table_args__ = (
        UniqueConstraint("race_id", "constructor_id"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("points >= 0", name="points_non_negative"),
        CheckConstraint("wins >= 0", name="wins_non_negative"),
        Index("ix_constructor_standings_constructor_id", "constructor_id"),
    )
