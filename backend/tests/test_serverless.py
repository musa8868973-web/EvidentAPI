"""Serverless configuration, URL normalization, CORS, and Vercel entrypoint tests."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.core.rate_limit import InMemoryRateLimitStore, enforce_rate_limit
from app.core.security import is_valid_request_origin

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_async_database_config_normalizes_managed_postgres_urls() -> None:
    settings = Settings(
        _env_file=None,
        app_secret_key="x" * 32,
        encryption_key="y" * 32,
        database_url="postgres://user:pass@ep-demo.neon.tech:5432/neondb?sslmode=require&channel_binding=require",
        redis_url="memory://",
    )
    url, connect_args = settings.async_database_config
    assert url.startswith("postgresql+asyncpg://")
    assert "sslmode=" not in url
    assert "channel_binding=" not in url
    assert connect_args == {"ssl": "require"}
    assert settings.sync_database_url.startswith("postgresql+psycopg://")


def test_supabase_transaction_pooler_disables_prepared_statements_and_enforces_ssl() -> None:
    settings = Settings(
        _env_file=None,
        app_secret_key="x" * 32,
        encryption_key="y" * 32,
        database_url=(
            "postgresql://postgres.projectref:secret@aws-1-ap-northeast-1.pooler.supabase.com:6543/postgres"
        ),
        redis_url="memory://",
    )
    assert settings.is_supabase_transaction_pooler is True
    assert settings.should_use_null_pool is True
    url, connect_args = settings.async_database_config
    assert url.startswith("postgresql+asyncpg://")
    assert connect_args == {
        "ssl": "require",
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
    }
    assert "sslmode=require" in settings.sync_database_url


def test_allowed_origins_list_supports_vercel_production_branch_and_preview(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "evidentapi.vercel.app")
    monkeypatch.setenv("VERCEL_BRANCH_URL", "evidentapi-git-main-team.vercel.app")
    monkeypatch.setenv("VERCEL_URL", "evidentapi-preview.vercel.app")
    settings = Settings(
        _env_file=None,
        app_secret_key="x" * 32,
        encryption_key="y" * 32,
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="memory://",
        frontend_url="https://app.evidentapi.dev/",
        additional_cors_origins="http://127.0.0.1:5173, *",
    )
    assert settings.allowed_origins_list == [
        "https://app.evidentapi.dev",
        "http://127.0.0.1:5173",
        "https://evidentapi.vercel.app",
        "https://evidentapi-git-main-team.vercel.app",
        "https://evidentapi-preview.vercel.app",
    ]
    for origin in settings.allowed_origins_list:
        assert is_valid_request_origin(
            origin_header=origin,
            referer_header=None,
            allowed_frontend_url=settings.frontend_url,
            allowed_origins=settings.allowed_origins_list,
        )
    assert not is_valid_request_origin(
        origin_header="https://evil.example.com",
        referer_header=None,
        allowed_frontend_url=settings.frontend_url,
        allowed_origins=settings.allowed_origins_list,
    )


def test_bare_frontend_url_normalizes_to_https_and_rejects_unlisted_origins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VERCEL_URL", raising=False)
    monkeypatch.delenv("VERCEL_BRANCH_URL", raising=False)
    monkeypatch.delenv("VERCEL_PROJECT_PRODUCTION_URL", raising=False)
    settings = Settings(
        _env_file=None,
        app_secret_key="x" * 32,
        encryption_key="y" * 32,
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="memory://",
        frontend_url="evidentapi.vercel.app",
    )
    assert settings.allowed_origins_list == ["https://evidentapi.vercel.app"]
    assert is_valid_request_origin(
        origin_header="https://evidentapi.vercel.app",
        referer_header=None,
        allowed_frontend_url=settings.frontend_url,
        allowed_origins=settings.allowed_origins_list,
    )
    assert not is_valid_request_origin(
        origin_header="https://other.vercel.app",
        referer_header=None,
        allowed_frontend_url=settings.frontend_url,
        allowed_origins=settings.allowed_origins_list,
    )


async def test_require_origin_dependency_allows_vercel_production_url_and_blocks_evil(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi import Depends, FastAPI

    from app.api.dependencies import require_origin
    from app.core.config import get_settings

    monkeypatch.setenv("APP_SECRET_KEY", "x" * 32)
    monkeypatch.setenv("ENCRYPTION_KEY", "y" * 32)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("REDIS_URL", "memory://")
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "evidentapi-prod.vercel.app")
    get_settings.cache_clear()

    test_app = FastAPI()

    @test_app.post("/probe")
    def _probe(_: None = Depends(require_origin)) -> dict[str, bool]:
        return {"ok": True}

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=test_app),
            base_url="https://evidentapi-prod.vercel.app",
        ) as client:
            ok_res = await client.post(
                "/probe",
                headers={"Origin": "https://evidentapi-prod.vercel.app"},
            )
            assert ok_res.status_code == 200

            bad_res = await client.post(
                "/probe",
                headers={"Origin": "https://attacker.example.com"},
            )
            assert bad_res.status_code == 403
            assert bad_res.json()["detail"] == "Invalid request origin."
    finally:
        get_settings.cache_clear()


async def test_memory_rate_limit_store_enforces_window() -> None:
    store = InMemoryRateLimitStore()
    await enforce_rate_limit(store, key="rl:mem:1", limit=2, window_seconds=60)
    await enforce_rate_limit(store, key="rl:mem:1", limit=2, window_seconds=60)
    assert await store.ttl("rl:mem:1") >= 0


async def test_vercel_api_and_cron_entrypoints_import_and_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_SECRET_KEY", "x" * 32)
    monkeypatch.setenv("ENCRYPTION_KEY", "y" * 32)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("REDIS_URL", "memory://")
    monkeypatch.setenv("CRON_SECRET", "super-secret-cron-token")

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    api_index = importlib.import_module("api.index")
    api_cron = importlib.import_module("api.cron")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api_index.app),
        base_url="http://testserver",
    ) as client:
        health = await client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api_cron.app),
        base_url="http://testserver",
    ) as cron_client:
        unauth = await cron_client.get("/api/cron")
        assert unauth.status_code == 401
        wrong = await cron_client.get(
            "/api/cron",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert wrong.status_code == 401
