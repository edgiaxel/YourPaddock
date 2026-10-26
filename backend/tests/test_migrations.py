import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import app.db.models  # noqa: F401
from app.db.base import Base
from tests.conftest import alembic_config

EXPECTED_TABLES = {
    "sources",
    "source_items",
    "source_item_versions",
    "stories",
    "story_items",
    "claims",
    "seasons",
    "circuits",
    "races",
    "race_sessions",
    "drivers",
    "constructors",
    "race_results",
    "driver_standings",
    "constructor_standings",
    "refresh_runs",
    "investigations",
    "investigation_evidence",
    "refresh_run_sources",
    "item_extractions",
    "item_entities",
    "briefings",
    "briefing_stories",
}


def _engine(url: str):
    return create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))


def _schema_signature(engine) -> dict:
    """Comparable snapshot of columns, indexes and constraints (type objects don't compare equal)."""
    insp = inspect(engine)
    return {
        table: {
            "columns": [(c["name"], str(c["type"]), c["nullable"], c["default"]) for c in insp.get_columns(table)],
            "indexes": sorted((i["name"], tuple(i["column_names"]), i["unique"]) for i in insp.get_indexes(table)),
            "uniques": sorted(u["name"] for u in insp.get_unique_constraints(table)),
            "checks": sorted((c["name"], c["sqltext"]) for c in insp.get_check_constraints(table)),
            "fks": sorted(f["name"] for f in insp.get_foreign_keys(table)),
        }
        for table in sorted(EXPECTED_TABLES)
    }


def test_migrations_initialise_a_clean_database(empty_database_url):
    engine = _engine(empty_database_url)
    assert inspect(engine).get_table_names() == []

    command.upgrade(alembic_config(empty_database_url), "head")

    tables = set(inspect(engine).get_table_names())
    assert EXPECTED_TABLES <= tables
    assert tables - EXPECTED_TABLES == {"alembic_version"}
    engine.dispose()


def test_reapplying_migrations_is_a_noop(empty_database_url):
    config = alembic_config(empty_database_url)
    command.upgrade(config, "head")
    engine = _engine(empty_database_url)
    with engine.connect() as conn:
        before = conn.execute(text("SELECT version_num FROM alembic_version")).all()
    schema_before = _schema_signature(engine)

    command.upgrade(config, "head")  # second application
    command.upgrade(config, "head")  # and a third

    with engine.connect() as conn:
        after = conn.execute(text("SELECT version_num FROM alembic_version")).all()
    assert before == after == [("0005",)]
    assert _schema_signature(engine) == schema_before
    engine.dispose()


def test_models_and_migrations_have_not_drifted(database_url):
    """If this fails, a model changed without a matching Alembic migration."""
    engine = _engine(database_url)
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_type": True, "compare_server_default": True})
        diff = compare_metadata(context, Base.metadata)
    engine.dispose()
    assert diff == []


def test_downgrade_is_refused_without_explicit_opt_in(empty_database_url, monkeypatch):
    config = alembic_config(empty_database_url)
    command.upgrade(config, "head")
    monkeypatch.delenv("ALLOW_DESTRUCTIVE_MIGRATIONS", raising=False)

    with pytest.raises(RuntimeError, match="Refusing to downgrade"):
        command.downgrade(config, "base")

    engine = _engine(empty_database_url)
    assert EXPECTED_TABLES <= set(inspect(engine).get_table_names())  # nothing was dropped
    engine.dispose()


def test_downgrade_then_upgrade_roundtrip_on_disposable_database(empty_database_url, monkeypatch):
    config = alembic_config(empty_database_url)
    monkeypatch.setenv("ALLOW_DESTRUCTIVE_MIGRATIONS", "1")
    command.upgrade(config, "head")
    command.downgrade(config, "base")

    engine = _engine(empty_database_url)
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}

    command.upgrade(config, "head")
    assert EXPECTED_TABLES <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_migration_is_transactional_and_failure_leaves_no_partial_schema(empty_database_url):
    """A conflicting pre-existing table makes the migration fail midway; nothing may remain."""
    engine = _engine(empty_database_url)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE stories (id int)"))  # collides with the migration

    with pytest.raises(Exception):  # noqa: B017 - driver-level DuplicateTable wrapped by SQLAlchemy
        command.upgrade(alembic_config(empty_database_url), "head")

    tables = set(inspect(engine).get_table_names())
    assert tables == {"stories"}  # no half-created schema, no alembic_version
    engine.dispose()


def test_new_migrations_apply_on_top_of_existing_data_without_touching_it(empty_database_url):
    config = alembic_config(empty_database_url)
    command.upgrade(config, "0001")
    engine = _engine(empty_database_url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO sources (slug, name, base_url, source_type, access_method) "
            "VALUES ('keep-me', 'Keep me', 'https://x.test', 'api', 'api')"))
        conn.execute(text("INSERT INTO refresh_runs (trigger_type, status, finished_at) VALUES ('manual', 'success', now())"))
    assert "refresh_run_sources" not in inspect(engine).get_table_names()

    command.upgrade(config, "head")

    assert "refresh_run_sources" in inspect(engine).get_table_names()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT slug FROM sources")).scalars().all() == ["keep-me"]
        assert conn.execute(text("SELECT count(*) FROM refresh_runs")).scalar() == 1
    engine.dispose()
