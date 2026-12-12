"""Shared test harness.

Principles
- Tests never use a developer's or production database. The real PostgreSQL named by
  TEST_DATABASE_URL is required for ``db`` tests, and must pass fail-closed safety checks
  (approved local host, exact database name ``evidentapi_test``, and ``ALLOW_TEST_DB_RESET=1``).
- Application settings for tests come from values generated per run, never from ``.env``.
- Isolation: every test runs inside an outer transaction that is rolled back. Code under test
  may call ``commit()``; it becomes a SAVEPOINT release (``join_transaction_mode``).
- Both execution contexts are covered: ``db_session`` (AsyncSession, API side) and
  ``sync_db_session`` (Session, Celery side), against the same database.
"""

import base64
import os
import secrets
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest

# --- Settings for tests: must be in the environment before any ``app`` module is imported. ---
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

os.environ["APP_ENV"] = "test"
os.environ["APP_SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["ENCRYPTION_KEY"] = base64.urlsafe_b64encode(os.urandom(32)).decode()
os.environ["COOKIE_SECURE"] = "false"
# Dead placeholders unless a test database is configured, so nothing can reach a real database.
os.environ["DATABASE_URL"] = (
    TEST_DATABASE_URL or "postgresql+asyncpg://localhost:1/unconfigured_test"
)
os.environ["REDIS_URL"] = "redis://127.0.0.1:1/0"

import httpx  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.dependencies import get_db_session  # noqa: E402
from app.db.session import get_engine, get_session_factory  # noqa: E402
from app.db.sync_session import get_sync_engine, get_sync_session_factory  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.db_safety import UnsafeTestDatabaseError, validate_test_database_reset  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _require_database() -> str:
    """Return the validated test database URL, skipping (or failing in CI) when unavailable."""
    if not TEST_DATABASE_URL:
        message = "TEST_DATABASE_URL is not set; start docker-compose.dev.yml and set it"
        if os.environ.get("REQUIRE_DB_TESTS") == "1":
            pytest.fail(message)
        pytest.skip(message)
    try:
        validate_test_database_reset(
            TEST_DATABASE_URL,
            allow_reset=os.environ.get("ALLOW_TEST_DB_RESET"),
        )
    except UnsafeTestDatabaseError as exc:
        pytest.fail(str(exc))
    return TEST_DATABASE_URL


def reset_and_migrate_test_database(
    database_url: str,
    *,
    allow_reset: str | None,
) -> str:
    """Validate safety preconditions, then wipe and migrate the dedicated test database."""
    validated_url = validate_test_database_reset(database_url, allow_reset=allow_reset)
    url = validated_url.set(drivername="postgresql+psycopg")

    maintenance = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    with maintenance.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    maintenance.dispose()

    target = create_engine(url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with target.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    target.dispose()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(config, "head")
    return database_url


@pytest.fixture(autouse=True)
def _reset_caches() -> Iterator[None]:
    """Settings and lazily created engines are cached; never leak them between tests."""
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    get_sync_engine.cache_clear()
    get_sync_session_factory.cache_clear()


@pytest.fixture(scope="session")
def database_url() -> str:
    return _require_database()


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    """Create the test database if missing, wipe its schema, and apply all Alembic migrations.

    Wiping on every run guarantees tests exercise the real migration path, not leftovers.
    """
    get_settings.cache_clear()
    try:
        reset_and_migrate_test_database(
            database_url,
            allow_reset=os.environ.get("ALLOW_TEST_DB_RESET"),
        )
    except UnsafeTestDatabaseError as exc:
        pytest.fail(str(exc))
    get_settings.cache_clear()
    return database_url


@pytest.fixture
async def db_session(migrated_database: str) -> AsyncIterator[AsyncSession]:
    """AsyncSession whose work (including commits) is rolled back when the test ends."""
    engine = create_async_engine(migrated_database, poolclass=NullPool)
    async with engine.connect() as connection:
        outer = await connection.begin()
        session = AsyncSession(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()
    await engine.dispose()


@pytest.fixture
def sync_db_session(migrated_database: str) -> Iterator[Session]:
    """Synchronous Session (Celery side) with the same rollback-per-test isolation."""
    url = make_url(migrated_database).set(drivername="postgresql+psycopg")
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        outer = connection.begin()
        session = Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            session.close()
            outer.rollback()
    engine.dispose()


@pytest.fixture
def app(db_session: AsyncSession) -> FastAPI:
    """A fresh application whose database dependency yields the isolated test session."""
    application = create_app()

    async def _override() -> AsyncIterator[AsyncSession]:
        yield db_session

    application.dependency_overrides[get_db_session] = _override
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http
