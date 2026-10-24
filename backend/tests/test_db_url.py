import pytest

from app.core.config import Settings, settings
from app.db.session import Database
from app.db.url import (
    DatabaseConfigError,
    connect_args_for,
    is_pooled_host,
    normalize_database_url,
)

NEON_POOLED = "postgresql://app_user:s3cret-pw@ep-cool-name-123456-pooler.us-east-2.aws.neon.tech/neondb"
NEON_DIRECT = "postgresql://app_user:s3cret-pw@ep-cool-name-123456.us-east-2.aws.neon.tech/neondb"


def test_plain_postgresql_scheme_is_mapped_to_psycopg3():
    url = normalize_database_url(NEON_POOLED)
    assert url.drivername == "postgresql+psycopg"


def test_postgres_alias_scheme_is_accepted():
    assert normalize_database_url("postgres://u:p@localhost/db").drivername == "postgresql+psycopg"


def test_neon_hosts_default_to_sslmode_require():
    assert normalize_database_url(NEON_DIRECT).query["sslmode"] == "require"


def test_explicit_sslmode_and_channel_binding_are_preserved():
    url = normalize_database_url(NEON_DIRECT + "?sslmode=verify-full&channel_binding=require")
    assert url.query["sslmode"] == "verify-full"
    assert url.query["channel_binding"] == "require"


def test_local_hosts_do_not_force_ssl():
    assert "sslmode" not in normalize_database_url("postgresql://u:p@localhost/db").query


def test_pooled_endpoint_detection_and_prepared_statements_disabled():
    assert is_pooled_host(normalize_database_url(NEON_POOLED))
    assert not is_pooled_host(normalize_database_url(NEON_DIRECT))
    pooled_args = connect_args_for(normalize_database_url(NEON_POOLED), connect_timeout_seconds=7)
    assert pooled_args == {"connect_timeout": 7, "prepare_threshold": None}
    direct_args = connect_args_for(normalize_database_url(NEON_DIRECT), connect_timeout_seconds=7)
    assert direct_args == {"connect_timeout": 7}


@pytest.mark.parametrize(
    "bad",
    [
        "not a url",
        "mysql://u:p@h/db",
        "postgresql+asyncpg://u:p@h/db",
        "postgresql://u:p@h",  # no database name
        "postgresql:///db",  # no host
    ],
)
def test_invalid_urls_fail_clearly_without_leaking_the_url(bad):
    with pytest.raises(DatabaseConfigError) as excinfo:
        normalize_database_url(bad)
    assert "p@h" not in str(excinfo.value)


def test_config_error_never_contains_password():
    with pytest.raises(DatabaseConfigError) as excinfo:
        normalize_database_url("mysql://user:s3cret-pw@h/db")
    assert "s3cret-pw" not in str(excinfo.value)


def test_settings_hide_the_database_password_from_repr():
    configured = Settings(database_url=NEON_POOLED)
    assert "s3cret-pw" not in repr(configured)
    assert "s3cret-pw" not in str(configured.model_dump())


def test_blank_database_url_is_treated_as_unset():
    assert Settings(database_url="  ").database_url is None
    assert Database.from_settings(Settings(database_url="")) is None


def test_test_environment_never_sees_a_real_database_url():
    # conftest blanks DATABASE_URL before the app is imported.
    assert settings.database_url is None
    assert settings.database_url_direct is None
