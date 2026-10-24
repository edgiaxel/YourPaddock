"""The common source-adapter contract.

Adapters FETCH and PARSE only. They never touch the database or an LLM; the refresh service
persists their normalized output. Adapters either return an :class:`AdapterResult` (possibly
partial, with failures listed) or raise :class:`~app.sources.errors.SourceError` when nothing
usable could be read. A failed fetch is never an empty result.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.db.enums import SessionType
from app.schemas.common import NonBlankStr, UTCDatetime
from app.sources.errors import ErrorKind


class NormalizedSourceItem(BaseModel):
    """One article/document as published by a source, after normalization."""

    model_config = ConfigDict(extra="forbid")

    external_id: NonBlankStr | None = None
    canonical_url: NonBlankStr
    title: NonBlankStr
    author: str | None = None
    # Publication time exactly as the source states it; None when the source gives none.
    published_at: UTCDatetime | None = None
    # Permitted excerpt/summary only. The hash below is computed from title + this text.
    normalized_text: str | None = None
    content_hash: NonBlankStr
    item_type: str | None = None
    language: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


# --- structured data (calendar / results / standings) -------------------------------------


@dataclass(frozen=True)
class CircuitRecord:
    external_id: str
    name: str
    locality: str | None = None
    country: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None


@dataclass(frozen=True)
class DriverRecord:
    external_id: str
    given_name: str
    family_name: str
    code: str | None = None
    nationality: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class ConstructorRecord:
    external_id: str
    name: str
    nationality: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class SessionRecord:
    session_type: SessionType
    starts_at: datetime  # tz-aware UTC; sessions without a published time are not emitted


@dataclass(frozen=True)
class RaceRecord:
    season: int
    round_number: int
    name: str
    race_date: date
    circuit: CircuitRecord | None = None
    sessions: tuple[SessionRecord, ...] = ()

    @property
    def external_id(self) -> str:
        return f"{self.season}-{self.round_number}"


@dataclass(frozen=True)
class ResultRecord:
    season: int
    round_number: int
    driver: DriverRecord
    constructor: ConstructorRecord
    position: int | None
    points: Decimal
    status: str | None = None
    grid_position: int | None = None
    laps: int | None = None


@dataclass(frozen=True)
class DriverStandingRecord:
    season: int
    round_number: int  # standings as published after this round
    driver: DriverRecord
    position: int
    points: Decimal
    wins: int


@dataclass(frozen=True)
class ConstructorStandingRecord:
    season: int
    round_number: int
    constructor: ConstructorRecord
    position: int
    points: Decimal
    wins: int


@dataclass
class StructuredSnapshot:
    races: list[RaceRecord] = field(default_factory=list)
    results: list[ResultRecord] = field(default_factory=list)
    driver_standings: list[DriverStandingRecord] = field(default_factory=list)
    constructor_standings: list[ConstructorStandingRecord] = field(default_factory=list)
    # True only when the results component was fetched completely. Lets persistence tell
    # "no results exist for this round" apart from "we could not read results this time".
    results_complete: bool = False

    @property
    def record_count(self) -> int:
        return (
            len(self.races)
            + sum(len(r.sessions) for r in self.races)
            + len(self.results)
            + len(self.driver_standings)
            + len(self.constructor_standings)
        )


# --- adapter I/O ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ComponentFailure:
    """Part of a source that could not be read while other parts were (partial failure)."""

    component: str
    kind: ErrorKind
    message: str


@dataclass
class AdapterResult:
    items: list[NormalizedSourceItem] = field(default_factory=list)
    structured: StructuredSnapshot | None = None
    failures: list[ComponentFailure] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # Records that were present but unusable (malformed). They are never persisted.
    invalid_records: int = 0
    requests_made: int = 0

    @property
    def discovered(self) -> int:
        return len(self.items) + (self.structured.record_count if self.structured else 0)


@dataclass(frozen=True)
class FetchContext:
    since: datetime | None  # last successful check, if known (adapters may ignore it)
    limit: int  # maximum items to return


class SourceAdapter(Protocol):
    """Implemented by every source. ``slug`` matches the ``sources.slug`` registry key."""

    slug: str

    async def fetch(self, ctx: FetchContext) -> AdapterResult: ...
