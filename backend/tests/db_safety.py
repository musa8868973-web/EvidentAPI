"""Fail-closed safety validation for destructive test database operations."""

from sqlalchemy.engine import URL, make_url

APPROVED_TEST_DB_NAMES: frozenset[str] = frozenset({"evidentapi_test"})
APPROVED_TEST_DB_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})


class UnsafeTestDatabaseError(RuntimeError):
    """Raised when test database configuration fails fail-closed safety checks."""


def validate_test_database_reset(
    database_url: str | None,
    *,
    allow_reset: str | None,
) -> URL:
    """Validate all safety conditions before any destructive test database SQL runs.

    Fails closed if:
    - ``database_url`` is missing or unparseable
    - driver is not PostgreSQL
    - host is missing, remote, or overridden via query parameters
    - database name is not an exact approved dedicated test database name
    - ``ALLOW_TEST_DB_RESET`` is not explicitly ``"1"``
    """
    if not database_url:
        raise UnsafeTestDatabaseError("TEST_DATABASE_URL is not set.")

    try:
        url = make_url(database_url)
    except Exception as exc:
        raise UnsafeTestDatabaseError(f"Invalid TEST_DATABASE_URL: {exc}") from exc

    if not url.drivername.startswith("postgresql"):
        raise UnsafeTestDatabaseError(
            f"Refusing to reset non-PostgreSQL database driver {url.drivername!r}."
        )

    if "host" in url.query:
        raise UnsafeTestDatabaseError(
            "Refusing to reset test database: 'host' query parameter is not permitted."
        )

    host = (url.host or "").strip().lower()
    if host not in APPROVED_TEST_DB_HOSTS:
        allowed_hosts = ", ".join(sorted(APPROVED_TEST_DB_HOSTS))
        raise UnsafeTestDatabaseError(
            f"Refusing to reset test database on unapproved host {url.host!r}; "
            f"only local hosts ({allowed_hosts}) are allowed."
        )

    db_name = url.database or ""
    if db_name not in APPROVED_TEST_DB_NAMES:
        allowed_names = ", ".join(sorted(APPROVED_TEST_DB_NAMES))
        raise UnsafeTestDatabaseError(
            f"Refusing to reset unapproved database {db_name!r}; "
            f"expected one of: {allowed_names}."
        )

    if allow_reset != "1":
        raise UnsafeTestDatabaseError(
            "Refusing to run destructive test database reset: "
            "ALLOW_TEST_DB_RESET=1 must be explicitly set."
        )

    return url
