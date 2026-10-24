"""Alembic environment.

Connection rules:
* Programmatic callers (tests) may pass ``config.attributes["sqlalchemy_url"]`` (a string).
* Otherwise ``DATABASE_URL_DIRECT`` (unpooled Neon endpoint, recommended for DDL) is used,
  falling back to ``DATABASE_URL``.
Nothing here prints or logs the URL.
"""

import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import URL

import app.db.models  # noqa: F401  (registers models on Base.metadata)
from app.core.config import settings
from app.db.base import Base
from app.db.url import DatabaseConfigError, connect_args_for, is_pooled_host, normalize_database_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

logger = logging.getLogger("alembic.env")
target_metadata = Base.metadata


def _resolve_url() -> URL:
    explicit = config.attributes.get("sqlalchemy_url")
    if explicit is not None:
        return normalize_database_url(explicit)  # a plain string; str(URL) would mask the password

    secret = settings.database_url_direct or settings.database_url
    if secret is None:
        raise DatabaseConfigError(
            "No database configured for migrations. Set DATABASE_URL_DIRECT (preferred) "
            "or DATABASE_URL in the environment or .env."
        )
    url = normalize_database_url(secret.get_secret_value())
    if settings.database_url_direct is None and is_pooled_host(url):
        logger.warning(
            "Running migrations through a pooled endpoint. Set DATABASE_URL_DIRECT to the "
            "unpooled Neon connection string for schema changes."
        )
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_resolve_url().render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return

    url = _resolve_url()
    engine = create_engine(
        url,
        poolclass=pool.NullPool,
        connect_args=connect_args_for(url, connect_timeout_seconds=settings.db_connect_timeout_seconds),
    )
    with engine.connect() as conn:
        _run(conn)
    engine.dispose()


def _run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    # Transactional DDL: PostgreSQL rolls the whole migration back if any statement fails.
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
