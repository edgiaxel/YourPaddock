from datetime import UTC
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, StringConstraints

NonBlankStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _to_utc(value):
    return value.astimezone(UTC)


# Timezone-aware datetime normalised to UTC. Naive datetimes are rejected: the database
# stores TIMESTAMPTZ and we never guess a timezone. The UI formats for the user's timezone.
UTCDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]


class ReadModel(BaseModel):
    """Base for response models built from ORM rows."""

    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(BaseModel):
    code: str
    message: str
    # Optional safe identifiers (e.g. run_id) so clients can link to the relevant resource.
    details: dict[str, str] | None = None


class ErrorResponse(BaseModel):
    """Consistent, safe error body. Never contains connection strings or driver messages."""

    error: ErrorDetail
