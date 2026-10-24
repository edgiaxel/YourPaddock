"""Turn a user-supplied ``DATABASE_URL`` into a driver-ready SQLAlchemy URL.

Pure functions only (no I/O) so the rules for Neon are easy to unit test. Error
messages never include the URL: it contains credentials.
"""

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

DRIVER = "postgresql+psycopg"
_ACCEPTED_SCHEMES = {"postgresql", "postgres", DRIVER}


class DatabaseConfigError(RuntimeError):
    """The database is misconfigured. The message is safe to log and show."""


def normalize_database_url(raw: str) -> URL:
    """Parse ``raw`` and return a ``postgresql+psycopg`` URL.

    * ``postgres://`` and ``postgresql://`` (what Neon hands out) are mapped to psycopg 3.
    * Other explicit drivers are rejected rather than silently rewritten.
    * Neon hosts default to ``sslmode=require`` when the string does not say otherwise.
    """
    try:
        url = make_url(raw.strip())
    except ArgumentError:
        raise DatabaseConfigError("DATABASE_URL is not a valid database URL.") from None

    if url.drivername not in _ACCEPTED_SCHEMES:
        raise DatabaseConfigError(
            "DATABASE_URL must be a PostgreSQL URL (postgresql://...). "
            "Other SQLAlchemy drivers are not supported."
        )
    if not url.host and "host" not in url.query:
        raise DatabaseConfigError("DATABASE_URL must include a database host.")
    if not url.database:
        raise DatabaseConfigError("DATABASE_URL must include a database name.")

    url = url.set(drivername=DRIVER)
    if is_neon_host(url) and "sslmode" not in url.query:
        url = url.update_query_dict({"sslmode": "require"})
    return url


def is_neon_host(url: URL) -> bool:
    return bool(url.host) and url.host.endswith(".neon.tech")


def is_pooled_host(url: URL) -> bool:
    """Neon pooled endpoints are the direct endpoint host with ``-pooler`` in the first label."""
    return bool(url.host) and "-pooler" in url.host.split(".", 1)[0]


def connect_args_for(url: URL, *, connect_timeout_seconds: int) -> dict[str, object]:
    """Driver arguments for ``url``.

    Neon's pooler runs PgBouncer in transaction mode, where server-side prepared statements
    are not safe across pooled connections, so psycopg's auto-prepare is disabled there.
    """
    args: dict[str, object] = {"connect_timeout": connect_timeout_seconds}
    if is_pooled_host(url):
        args["prepare_threshold"] = None
    return args
