import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.enums import ErrorKind, RefreshPhase, RefreshStatus, RefreshTrigger, SourceRunStatus
from app.schemas.common import ReadModel, UTCDatetime


class RefreshError(BaseModel):
    """One safe-to-expose source failure. Do not put URLs with credentials or raw bodies here."""

    model_config = ConfigDict(extra="forbid")

    source_slug: str | None = None
    message: str = Field(min_length=1, max_length=500)


class RunAnalysisProgress(BaseModel):
    """Item processing after ingestion: rule-based processing and bounded model extraction."""

    model_config = ConfigDict(extra="forbid")

    items_processed: int = Field(default=0, ge=0)
    items_extracted: int = Field(default=0, ge=0)
    extraction_failures: int = Field(default=0, ge=0)
    extraction_pending: int = Field(default=0, ge=0)
    analysis_error: str | None = Field(default=None, max_length=300)


class RefreshRunFinish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[RefreshStatus.SUCCESS, RefreshStatus.PARTIAL_SUCCESS, RefreshStatus.FAILED]
    sources_attempted: int = Field(default=0, ge=0)
    items_discovered: int = Field(default=0, ge=0)
    items_new: int = Field(default=0, ge=0)
    items_updated: int = Field(default=0, ge=0)
    items_skipped: int = Field(default=0, ge=0)
    errors: list[RefreshError] = Field(default_factory=list)
    summary: str | None = None
    finished_at: UTCDatetime | None = None
    analysis: RunAnalysisProgress | None = None

    @model_validator(mode="after")
    def _failures_must_be_visible(self) -> "RefreshRunFinish":
        # A source failure must never be reported as a clean success / "no new updates".
        if self.errors and self.status == RefreshStatus.SUCCESS:
            raise ValueError("a run with errors cannot have status 'success'")
        return self


class RefreshRunSourceRead(BaseModel):
    """Outcome of checking one source in a run. ``failed`` is never the same as ``no_changes``."""

    source_id: uuid.UUID
    source_slug: str
    source_name: str
    status: SourceRunStatus
    started_at: UTCDatetime
    finished_at: UTCDatetime
    requests_made: int
    items_discovered: int
    items_new: int
    items_updated: int
    items_unchanged: int
    items_invalid: int
    error_kind: ErrorKind | None
    error_message: str | None
    warnings: list[str]


class RefreshAccepted(BaseModel):
    run_id: uuid.UUID
    status: RefreshStatus


class RefreshRunRead(ReadModel):
    id: uuid.UUID
    trigger_type: RefreshTrigger
    status: RefreshStatus
    started_at: UTCDatetime
    finished_at: UTCDatetime | None
    sources_attempted: int
    items_discovered: int
    items_new: int
    items_updated: int
    items_skipped: int
    errors: list[RefreshError]
    summary: str | None
    phase: RefreshPhase | None = None
    items_processed: int = 0
    items_extracted: int = 0
    extraction_failures: int = 0
    extraction_pending: int = 0
    analysis_error: str | None = None
    sources: list[RefreshRunSourceRead] = Field(default_factory=list)

    @classmethod
    def from_run(cls, run) -> "RefreshRunRead":
        """Build from a ``RefreshRun`` loaded with ``source_results`` and their ``source``."""
        read = cls.model_validate(run)
        read.sources = [
            RefreshRunSourceRead(
                source_id=row.source_id,
                source_slug=row.source.slug,
                source_name=row.source.name,
                status=row.status,
                started_at=row.started_at,
                finished_at=row.finished_at,
                requests_made=row.requests_made,
                items_discovered=row.items_discovered,
                items_new=row.items_new,
                items_updated=row.items_updated,
                items_unchanged=row.items_unchanged,
                items_invalid=row.items_invalid,
                error_kind=row.error_kind,
                error_message=row.error_message,
                warnings=row.warnings,
            )
            for row in run.source_results
        ]
        return read
