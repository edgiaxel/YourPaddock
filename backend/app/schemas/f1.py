from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import computed_field

from app.schemas.common import ReadModel, UTCDatetime
from app.schemas.news import ChangesResponse, NewsItemOut, RefreshBrief, SourceFreshness, StoryCard


class CircuitOut(ReadModel):
    id: UUID
    external_id: str
    name: str
    locality: str | None = None
    country: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None


class SessionOut(ReadModel):
    id: UUID
    session_type: str
    starts_at: UTCDatetime
    status: str


class DriverOut(ReadModel):
    id: UUID
    external_id: str
    code: str | None = None
    given_name: str
    family_name: str
    nationality: str | None = None
    url: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def full_name(self) -> str:
        return f"{self.given_name} {self.family_name}".strip()


class ConstructorOut(ReadModel):
    id: UUID
    external_id: str
    name: str
    nationality: str | None = None
    url: str | None = None


class RaceResultOut(ReadModel):
    id: UUID
    position: int | None = None
    points: Decimal
    status: str | None = None
    grid_position: int | None = None
    laps: int | None = None
    driver: DriverOut
    constructor: ConstructorOut
    source_id: UUID | None = None
    fetched_at: UTCDatetime | None = None


class RaceSummaryOut(ReadModel):
    id: UUID
    season: int
    round_number: int
    name: str
    race_date: date
    official_url: str | None = None
    status: str
    circuit: CircuitOut | None = None
    sessions: list[SessionOut] = []
    has_results: bool = False
    source_id: UUID | None = None
    fetched_at: UTCDatetime | None = None


class RaceDetailOut(RaceSummaryOut):
    results: list[RaceResultOut] = []
    source_name: str | None = None
    source_url: str | None = None


class DriverStandingOut(ReadModel):
    id: UUID
    position: int
    points: Decimal
    wins: int
    driver: DriverOut
    constructor: ConstructorOut | None = None
    race_id: UUID
    round_number: int
    season: int
    source_name: str | None = None
    fetched_at: UTCDatetime | None = None


class ConstructorStandingOut(ReadModel):
    id: UUID
    position: int
    points: Decimal
    wins: int
    constructor: ConstructorOut
    race_id: UUID
    round_number: int
    season: int
    source_name: str | None = None
    fetched_at: UTCDatetime | None = None


class CalendarResponse(ReadModel):
    season: int
    available_seasons: list[int]
    races: list[RaceSummaryOut]
    next_race_id: UUID | None = None
    last_updated_at: UTCDatetime | None = None
    source_attribution: str = "Data via Jolpica-F1 (CC BY-NC-SA 4.0)"


class DriverStandingsResponse(ReadModel):
    season: int
    available_seasons: list[int]
    round_number: int | None = None
    round_name: str | None = None
    items: list[DriverStandingOut]
    last_updated_at: UTCDatetime | None = None
    source_attribution: str = "Data via Jolpica-F1 (CC BY-NC-SA 4.0)"


class ConstructorStandingsResponse(ReadModel):
    season: int
    available_seasons: list[int]
    round_number: int | None = None
    round_name: str | None = None
    items: list[ConstructorStandingOut]
    last_updated_at: UTCDatetime | None = None
    source_attribution: str = "Data via Jolpica-F1 (CC BY-NC-SA 4.0)"


class PulseDevelopment(ReadModel):
    title: str
    reported: str
    why_it_matters: str
    story_id: str
    source_item_ids: list[str] = []
    confidence: str
    status: str
    source_count: int = 0


class PulseOut(ReadModel):
    """Latest saved Paddock Pulse. `state` describes freshness, not a live model call."""

    state: str
    model_enabled: bool
    headline: str | None = None
    developments: list[PulseDevelopment] = []
    open_questions: list[str] = []
    watch_items: list[str] = []
    generated_at: UTCDatetime | None = None
    model_provider: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    error: str | None = None


class OverviewResponse(ReadModel):
    season: int
    next_race: RaceSummaryOut | None = None
    top_drivers: list[DriverStandingOut] = []
    top_constructors: list[ConstructorStandingOut] = []
    last_refresh_at: UTCDatetime | None = None
    active_sources_count: int = 0
    # Same records as /news, /stories and /news/changes — not a separate snapshot.
    timeline: list[StoryCard] = []
    top_news: list[NewsItemOut] = []
    changes: ChangesResponse | None = None
    latest_refresh: RefreshBrief | None = None
    news_sources: list[SourceFreshness] = []
    pulse: PulseOut | None = None
