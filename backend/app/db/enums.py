"""Closed value sets stored as TEXT and guarded by CHECK constraints.

TEXT + CHECK (rather than native PostgreSQL ENUM types) keeps migrations simple:
adding a value is a constraint swap instead of ``ALTER TYPE``.
"""

from enum import StrEnum


class SourceType(StrEnum):
    OFFICIAL = "official"
    API = "api"
    EDITORIAL = "editorial"
    TEAM = "team"
    FIA = "fia"


class AccessMethod(StrEnum):
    API = "api"
    RSS = "rss"
    HTML = "html"
    BROWSER = "browser"


class StoryCategory(StrEnum):
    # Matches the extraction contract in PROJECT_BRIEF.md section 11.
    TECHNICAL = "technical"
    TEAM_DRIVER = "team_driver"
    FIA_REGULATION = "fia_regulation"
    RACE_WEEKEND = "race_weekend"
    RESULT = "result"
    OTHER = "other"


class StoryStatus(StrEnum):
    DEVELOPING = "developing"
    CONFIRMED = "confirmed"
    RESOLVED = "resolved"
    STALE = "stale"
    DISPUTED = "disputed"


class StoryItemRelationship(StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    UPDATES = "updates"
    CONTEXT = "context"


class ClaimType(StrEnum):
    """How a source *presents* a statement; none of these mean independently verified."""

    FACT = "fact"
    ANALYSIS = "analysis"
    RUMOUR = "rumour"
    PREDICTION = "prediction"
    UNKNOWN = "unknown"


class ReportLabel(StrEnum):
    """How an item's ORIGINAL reporting presents its information (decided by code, not the model).

    Derived from the publisher's source type and the wording of the item itself. Model
    uncertainty never makes an item a rumour; see ``app/services/classification.py``.
    """

    OFFICIAL = "official"  # announcement/decision published by, or reported as from, an official body
    CONFIRMED = "confirmed"  # news reported as established fact
    ANALYSIS = "analysis"  # analysis, opinion, previews, features, betting tips
    RUMOUR = "rumour"  # the item itself presents the information as unconfirmed


class BriefingStatus(StrEnum):
    """Lifecycle of one Paddock Pulse row. A ready row is never deleted by a later failure."""

    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class ExtractionStatus(StrEnum):
    PENDING = "pending"  # rule-based processing done; model extraction not run yet
    COMPLETED = "completed"  # model extraction stored
    FAILED = "failed"  # model output unusable (retried on later runs up to a limit)
    SKIPPED = "skipped"  # no model provider configured; rule-based fields only


class EntityType(StrEnum):
    DRIVER = "driver"
    CONSTRUCTOR = "constructor"
    RACE = "race"
    REGULATION = "regulation"


class EntityMethod(StrEnum):
    RULE = "rule"  # name matched in the item text against structured data / keyword list
    MODEL = "model"  # named by the model, then grounded in the text and resolved by code


class RefreshPhase(StrEnum):
    FETCHING = "fetching"
    ANALYSING = "analysing"
    DONE = "done"


class RaceStatus(StrEnum):
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    POSTPONED = "postponed"


class SessionType(StrEnum):
    FP1 = "fp1"
    FP2 = "fp2"
    FP3 = "fp3"
    SPRINT_QUALIFYING = "sprint_qualifying"
    SPRINT = "sprint"
    QUALIFYING = "qualifying"
    RACE = "race"


class SessionStatus(StrEnum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class RefreshTrigger(StrEnum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"
    STARTUP = "startup"


class RefreshStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILED = "failed"


class InvestigationStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class SourceRunStatus(StrEnum):
    """Outcome of checking ONE source in a refresh run."""

    SUCCESS = "success"  # fetched; at least one item/record was new or changed
    NO_CHANGES = "no_changes"  # fetched; items present, none new or changed
    EMPTY = "empty"  # fetched successfully; the source returned zero items
    PARTIAL = "partial"  # some data was stored but a part failed or was malformed
    FAILED = "failed"  # nothing usable was read. NOT the same as "no changes"


class ErrorKind(StrEnum):
    NETWORK = "network"  # DNS/connect/TLS/reset
    TIMEOUT = "timeout"
    HTTP_STATUS = "http_status"  # unexpected status (404 moved feed, 5xx after retries, ...)
    RATE_LIMITED = "rate_limited"  # 429 / Retry-After beyond what we are willing to wait
    BLOCKED = "blocked"  # 401/403/451: we do NOT try to get around it
    PARSE = "parse"  # body is not what the adapter expects
    BUDGET = "budget"  # request budget exhausted
    INTERNAL = "internal"  # unexpected bug in our code
    DATABASE = "database"  # fetched fine but could not be stored
