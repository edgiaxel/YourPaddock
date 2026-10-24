import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.db.enums import AccessMethod, SourceType
from app.schemas.common import NonBlankStr, ReadModel, UTCDatetime


class SourceUpsert(BaseModel):
    """Registry entry for a source. Health fields are written by the refresh service only."""

    model_config = ConfigDict(extra="forbid")

    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$", max_length=64)
    name: NonBlankStr
    base_url: HttpUrl
    source_type: SourceType
    access_method: AccessMethod
    enabled: bool = True
    terms_url: HttpUrl | None = None
    terms_reviewed_at: UTCDatetime | None = None
    attribution_text: str | None = None
    owner: str | None = None
    rate_limit_seconds: Decimal | None = Field(default=None, ge=0)


class SourceRead(ReadModel):
    """Public source status. Contains no credentials."""

    id: uuid.UUID
    slug: str
    name: str
    base_url: str
    source_type: SourceType
    access_method: AccessMethod
    enabled: bool
    attribution_text: str | None
    last_attempt_at: UTCDatetime | None
    last_success_at: UTCDatetime | None
    last_error: str | None


class SourceItemUpsert(BaseModel):
    """What an adapter/refresh service hands the repository for one observed item."""

    model_config = ConfigDict(extra="forbid")

    source_id: uuid.UUID
    external_id: NonBlankStr | None = None
    canonical_url: HttpUrl
    title: NonBlankStr
    author: str | None = None
    published_at: UTCDatetime | None = None
    content_hash: NonBlankStr
    normalized_text: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
    item_type: str | None = None
    language: str | None = None
    observed_at: UTCDatetime | None = None

    @field_validator("canonical_url")
    @classmethod
    def _url_must_have_host(cls, value: HttpUrl) -> HttpUrl:
        if not value.host:
            raise ValueError("canonical_url must include a host")
        return value


class SourceItemRead(ReadModel):
    id: uuid.UUID
    source_id: uuid.UUID
    external_id: str | None
    canonical_url: str
    title: str
    author: str | None
    published_at: UTCDatetime | None
    first_seen_at: UTCDatetime
    last_seen_at: UTCDatetime
    item_type: str | None
    language: str | None
    is_available: bool
