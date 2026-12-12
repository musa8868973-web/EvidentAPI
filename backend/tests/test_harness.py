"""Proves the database test harness itself (needs PostgreSQL: TEST_DATABASE_URL)."""

from typing import Annotated

import httpx
import pytest
from fastapi import Depends, FastAPI
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.dependencies import get_db_session
from app.db.session import get_engine
from app.db.sync_session import get_sync_engine, sync_session

pytestmark = pytest.mark.db


async def test_health_endpoint_does_not_need_the_database(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_async_session_reaches_the_test_database(db_session: AsyncSession) -> None:
    database = (await db_session.execute(text("SELECT current_database()"))).scalar_one()
    assert database.endswith("_test")


def test_sync_session_reaches_the_same_database(sync_db_session: Session) -> None:
    database = sync_db_session.execute(text("SELECT current_database()")).scalar_one()
    assert database.endswith("_test")


def test_test_settings_never_use_dotenv_or_real_databases() -> None:
    settings = get_settings()
    assert settings.app_env == "test"
    assert settings.database_url.rsplit("/", 1)[-1].endswith("_test")


def test_migrations_were_applied_on_a_clean_schema(sync_db_session: Session) -> None:
    version_table = sync_db_session.execute(text("SELECT to_regclass('public.alembic_version')"))
    assert version_table.scalar_one() == "alembic_version"
    tables = set(
        sync_db_session.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).scalars()
    )
    assert {
        "alembic_version",
        "users",
        "auth_sessions",
        "teams",
        "team_members",
        "monitors",
        "probe_agents",
        "probe_jobs",
        "checks",
        "outbox_events",
        "monitor_state",
        "incidents",
        "alert_channels",
        "alert_rules",
        "alert_events",
        "maintenance_windows",
        "reports",
    }.issubset(tables)


async def test_commit_inside_a_test_is_invisible_to_other_connections(
    db_session: AsyncSession, migrated_database: str
) -> None:
    """Code under test may commit; the outer transaction must still keep it private."""
    await db_session.execute(text("CREATE TABLE harness_probe (id integer PRIMARY KEY)"))
    await db_session.execute(text("INSERT INTO harness_probe VALUES (1)"))
    await db_session.commit()
    assert (await db_session.execute(text("SELECT count(*) FROM harness_probe"))).scalar_one() == 1

    url = make_url(migrated_database).set(drivername="postgresql+psycopg")
    other = create_engine(url, poolclass=NullPool)
    with other.connect() as connection:
        visible = connection.execute(
            text("SELECT to_regclass('public.harness_probe')")
        ).scalar_one()
    other.dispose()
    assert visible is None


async def test_previous_tests_changes_were_rolled_back(db_session: AsyncSession) -> None:
    visible = (
        await db_session.execute(text("SELECT to_regclass('public.harness_probe')"))
    ).scalar_one()
    assert visible is None


async def test_dependency_override_hands_routes_the_isolated_session(
    app: FastAPI, client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    seen: list[AsyncSession] = []

    @app.get("/_test/session")
    async def route(session: Annotated[AsyncSession, Depends(get_db_session)]) -> dict[str, bool]:
        seen.append(session)
        return {"ok": True}

    response = await client.get("/_test/session")
    assert response.status_code == 200
    assert seen == [db_session]


def test_app_engines_use_the_configured_pools_and_drivers(migrated_database: str) -> None:
    settings = get_settings()
    api_pool, worker_pool = get_engine().pool, get_sync_engine().pool
    assert (api_pool.size(), api_pool._max_overflow) == (
        settings.db_api_pool_size,
        settings.db_api_max_overflow,
    )
    assert (worker_pool.size(), worker_pool._max_overflow) == (
        settings.db_worker_pool_size,
        settings.db_worker_max_overflow,
    )
    assert get_engine().dialect.driver == "asyncpg"
    assert get_sync_engine().dialect.driver == "psycopg"


def test_sync_session_helper_runs_a_real_query_and_closes(migrated_database: str) -> None:
    with sync_session() as session:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
    assert get_sync_engine().pool.checkedout() == 0
