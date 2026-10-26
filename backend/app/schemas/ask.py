"""Ask Paddock request and the stored investigation response."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.db.enums import InvestigationStatus
from app.schemas.common import UTCDatetime


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    story_id: UUID | None = None
    prior_investigation_id: UUID | None = None
    # When true, check the official news feed before answering. Never implied.
    request_fresh: bool = False
    # When true, ask a configured search provider for source links. Those links are not evidence.
    discover: bool = False


class StatementOut(BaseModel):
    text: str
    citations: list[str]
    kind: Literal["fact", "inference"]


class DiscoveryHitOut(BaseModel):
    title: str
    url: str
    snippet: str | None = None
    provider: str
    verified: bool = False


class EvidenceOut(BaseModel):
    label: str
    source_item_id: UUID
    title: str
    url: str
    publisher: str
    published_at: UTCDatetime | None = None
    event_at: UTCDatetime
    excerpt: str | None = None
    supporting_excerpts: list[str] = Field(default_factory=list)
    story_id: UUID | None = None
    used_in_answer: bool = False


class InvestigationRead(BaseModel):
    id: UUID
    question: str
    status: InvestigationStatus
    answer: str | None = None
    facts: list[StatementOut] = Field(default_factory=list)
    inferences: list[StatementOut] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    evidence: list[EvidenceOut] = Field(default_factory=list)
    discovery: list[DiscoveryHitOut] = Field(default_factory=list)
    discovery_error: str | None = None
    research_status: str | None = None
    story_id: UUID | None = None
    parent_id: UUID | None = None
    model_provider: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    latency_ms: int | None = None
    error: str | None = None
    created_at: UTCDatetime
    finished_at: UTCDatetime | None = None
