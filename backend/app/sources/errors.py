"""Source failure taxonomy.

Messages are built from a failure *kind* plus safe facts (host, HTTP status), never from raw
exception text or URLs: they are stored in PostgreSQL and shown in the UI.
"""

from app.db.enums import ErrorKind

__all__ = ["ErrorKind", "SourceError", "SourceParseError"]


class SourceError(Exception):
    """A source could not be read. ``message`` is safe to store and display."""

    def __init__(self, kind: ErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


class SourceParseError(SourceError):
    def __init__(self, message: str) -> None:
        super().__init__(ErrorKind.PARSE, message)
