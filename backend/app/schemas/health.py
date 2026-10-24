from pydantic import BaseModel

from app.db.session import DatabaseStatus


class DatabaseHealthResponse(BaseModel):
    """Status only. Never includes host, user, database name, or driver error text."""

    status: DatabaseStatus
    latency_ms: float | None = None
