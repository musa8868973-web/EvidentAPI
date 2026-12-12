"""Fail-closed safety tests for the test database reset harness."""

import pytest

from tests import conftest
from tests.db_safety import UnsafeTestDatabaseError, validate_test_database_reset


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://u:p@localhost:5432/evidentapi_test",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/evidentapi_test",
        "postgresql+asyncpg://u:p@[::1]:5432/evidentapi_test",
        "postgresql+psycopg://u:p@LOCALHOST:5432/evidentapi_test",
    ],
)
def test_approved_local_test_database_passes(url: str) -> None:
    parsed = validate_test_database_reset(url, allow_reset="1")
    assert parsed.database == "evidentapi_test"


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://u:p@db.prod.internal:5432/evidentapi_test",
        "postgresql+asyncpg://u:p@10.0.0.15:5432/evidentapi_test",
        "postgresql+asyncpg://u:p@192.168.1.10:5432/evidentapi_test",
        "postgresql+asyncpg://u:p@db:5432/evidentapi_test",
        "postgresql+asyncpg://u:p@/evidentapi_test",
        "postgresql+asyncpg://u:p@localhost:5432/evidentapi_test?host=remote.example.com",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/evidentapi_test?host=/var/run/postgresql",
    ],
)
def test_remote_or_unapproved_host_is_rejected(url: str) -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_reset(url, allow_reset="1")


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://u:p@127.0.0.1:5432/evidentapi",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/monitoring",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/postgres",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/evidentapi_dev",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/monitoring_test",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/prod_test",
        "postgresql+asyncpg://u:p@127.0.0.1:5432/",
    ],
)
def test_unapproved_database_name_is_rejected(url: str) -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_reset(url, allow_reset="1")


@pytest.mark.parametrize("allow_reset", [None, "", "0", "true", "yes", "True"])
def test_missing_or_invalid_reset_opt_in_is_rejected(allow_reset: str | None) -> None:
    url = "postgresql+asyncpg://u:p@127.0.0.1:5432/evidentapi_test"
    with pytest.raises(UnsafeTestDatabaseError, match="ALLOW_TEST_DB_RESET=1"):
        validate_test_database_reset(url, allow_reset=allow_reset)


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "not-a-valid-url",
        "sqlite+aiosqlite:///evidentapi_test",
        "mysql+pymysql://u:p@127.0.0.1:3306/evidentapi_test",
    ],
)
def test_missing_invalid_or_non_postgres_url_is_rejected(url: str | None) -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_reset(url, allow_reset="1")


@pytest.mark.parametrize(
    ("url", "allow_reset"),
    [
        ("postgresql+asyncpg://u:p@prod-db.example.com:5432/evidentapi_test", "1"),
        ("postgresql+asyncpg://u:p@127.0.0.1:5432/monitoring", "1"),
        ("postgresql+asyncpg://u:p@127.0.0.1:5432/prod_test", "1"),
        ("postgresql+asyncpg://u:p@127.0.0.1:5432/evidentapi_test", None),
        ("postgresql+asyncpg://u:p@127.0.0.1:5432/evidentapi_test", "0"),
    ],
)
def test_unsafe_configuration_never_reaches_destructive_sql(
    monkeypatch: pytest.MonkeyPatch,
    url: str,
    allow_reset: str | None,
) -> None:
    def _must_not_connect(*args: object, **kwargs: object) -> object:
        raise AssertionError("create_engine must not be called for an unsafe test database")

    def _must_not_migrate(*args: object, **kwargs: object) -> None:
        raise AssertionError("alembic upgrade must not be called for an unsafe test database")

    monkeypatch.setattr(conftest, "create_engine", _must_not_connect)
    monkeypatch.setattr(conftest.command, "upgrade", _must_not_migrate)

    with pytest.raises(UnsafeTestDatabaseError):
        conftest.reset_and_migrate_test_database(url, allow_reset=allow_reset)
