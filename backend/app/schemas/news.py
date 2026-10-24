"""Response contracts for the news feed, development timeline, story detail and freshness."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.db.enums import (
    ClaimType,
    EntityType,
    ExtractionStatus,
    RefreshPhase,
    RefreshStatus,
    RefreshTrigger,
    ReportLabel,
    SourceType,
    StoryCategory,
    StoryStatus,
)
from app.schemas.common import UTCDatetime
from app.schemas.refresh import RefreshError

FreshnessState = Literal["fresh", "stale", "failed", "never"]


class SourceRef(BaseModel):
    id: UUID
    slug: str
    name: str
    source_type: SourceType
    attribution_text: str | None = None


class EntityOut(BaseModel):
    type: EntityType
    # driver/constructor external id, race UUID (links to /races/{key}), or regulation slug.
    key: str
    name: str


class ModelProvenance(BaseModel):
    """Who produced a piece of model-written text. Present only for model output."""

    provider: str
    model: str
    prompt_version: str | None = None
    generated_at: UTCDatetime | None = None


class StoryRef(BaseModel):
    id: UUID
    title: str
    item_count: int


class NewsItemOut(BaseModel):
    id: UUID
    title: str
    url: str
    image_url: str | None = None
    excerpt: str | None = None
    author: str | None = None
    # As stated by the publisher; NULL when the source gives no date (then event_at = first_seen_at).
    published_at: UTCDatetime | None = None
    first_seen_at: UTCDatetime
    event_at: UTCDatetime
    last_changed_at: UTCDatetime | None = None
    version_count: int = 1
    source: SourceRef
    # NULL label means the item has not been processed yet (it is still shown).
    label: ReportLabel | None = None
    label_basis: str | None = None
    category: StoryCategory | None = None
    importance: int | None = None
    analysis_status: ExtractionStatus | None = None
    summary: str | None = None
    summary_provenance: ModelProvenance | None = None
    entities: list[EntityOut] = Field(default_factory=list)
    story: StoryRef | None = None


class SourceFreshness(BaseModel):
    id: UUID
    slug: str
    name: str
    source_type: SourceType
    enabled: bool
    state: FreshnessState
    last_attempt_at: UTCDatetime | None = None
    last_success_at: UTCDatetime | None = None
    last_error: str | None = None


class RefreshBrief(BaseModel):
    id: UUID
    status: RefreshStatus
    trigger_type: RefreshTrigger
    phase: RefreshPhase | None = None
    started_at: UTCDatetime
    finished_at: UTCDatetime | None = None
    items_new: int
    items_updated: int
    summary: str | None = None
    errors: list[RefreshError] = Field(default_factory=list)
    analysis_error: str | None = None


class NewsListResponse(BaseModel):
    items: list[NewsItemOut]
    total: int
    page: int
    page_size: int
    sources: list[SourceFreshness]
    latest_refresh: RefreshBrief | None = None


class FacetValue(BaseModel):
    key: str
    name: str
    count: int


class NewsFacets(BaseModel):
    labels: list[FacetValue]
    categories: list[FacetValue]
    sources: list[FacetValue]
    drivers: list[FacetValue]
    constructors: list[FacetValue]
    races: list[FacetValue]
    regulations: list[FacetValue]


class LeadItem(BaseModel):
    id: UUID
    title: str
    url: str
    image_url: str | None = None
    source_name: str


class StoryCard(BaseModel):
    id: UUID
    slug: str
    title: str
    summary: str | None = None
    summary_provenance: ModelProvenance | None = None
    category: StoryCategory
    status: StoryStatus
    importance: int
    first_published_at: UTCDatetime | None = None
    last_updated_at: UTCDatetime
    item_count: int
    source_count: int
    labels: list[ReportLabel]
    lead_item: LeadItem | None = None
    image_url: str | None = None
    entities: list[EntityOut] = Field(default_factory=list)


class StoryListResponse(BaseModel):
    items: list[StoryCard]
    total: int
    page: int
    page_size: int


class ClaimOut(BaseModel):
    id: UUID
    source_item_id: UUID
    text: str
    # How the SOURCE presents the statement; not independent verification.
    claim_type: ClaimType
    evidence_excerpt: str | None = None
    provenance: ModelProvenance | None = None


class StoryItemOut(NewsItemOut):
    # Main article text extracted from the original page. Not the surrounding page.
    article_text: str | None = None
    link_reason: str | None = None
    link_score: Decimal | None = None
    linked_at: UTCDatetime
    uncertainties: list[str] = Field(default_factory=list)
    claims: list[ClaimOut] = Field(default_factory=list)


class ClaimsByType(BaseModel):
    reported_as_fact: list[ClaimOut] = Field(default_factory=list)
    analysis: list[ClaimOut] = Field(default_factory=list)
    unconfirmed: list[ClaimOut] = Field(default_factory=list)  # rumours and predictions
    unknown: list[ClaimOut] = Field(default_factory=list)


class StoryDetail(StoryCard):
    items: list[StoryItemOut]
    claims: ClaimsByType
    related_stories: list[StoryCard] = Field(default_factory=list)
    last_analysed_at: UTCDatetime | None = None


class ChangeItem(BaseModel):
    kind: Literal["new", "updated"]
    observed_at: UTCDatetime
    item: NewsItemOut


class StructuredChange(BaseModel):
    source_name: str
    items_new: int
    items_updated: int


class ChangesResponse(BaseModel):
    """What changed since the previous successful refresh (the window ends now)."""

    since: UTCDatetime | None = None  # previous successful refresh; None = first import
    latest_success: RefreshBrief | None = None
    total: int
    items: list[ChangeItem]
    structured: list[StructuredChange] = Field(default_factory=list)


class AIStatusResponse(BaseModel):
    provider: str
    model: str | None = None
    enabled: bool
    reachable: bool
    model_available: bool
    detail: str | None = None
    # Whether the provider runs locally (Ollama) or sends content to a hosted service.
    runs_locally: bool
