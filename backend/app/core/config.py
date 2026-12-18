"""Centralized, typed application settings loaded from environment variables."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

# backend/app/core/config.py -> repository root is parents[3]
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",  # .env also holds docker-compose-only variables
    )

    app_env: Literal["development", "test", "production"] = "development"

    # Required: deliberately no defaults so a missing secret fails fast.
    app_secret_key: SecretStr
    encryption_key: SecretStr
    encryption_key_id: str = Field(default="v1", min_length=1, max_length=64)
    # Optional comma-separated "key_id:base64_key" pairs for decrypting rotated ciphertexts.
    encryption_previous_keys: SecretStr = SecretStr("")
    database_url: str
    redis_url: str

    frontend_url: str = "http://localhost:5173"
    additional_cors_origins: str = ""
    cookie_secure: bool = True  # secure by default; .env.example sets false for local dev
    probe_region: str = "local"
    cron_secret: SecretStr = SecretStr("")

    # Session, CSRF, and auth rate-limiting settings
    session_ttl_seconds: int = Field(default=604800, ge=60)  # 7 days
    session_cookie_name: str = "evident_session"
    csrf_cookie_name: str = "evident_csrf"
    auth_rate_limit_login_per_minute: int = Field(default=10, ge=1)
    auth_rate_limit_register_per_minute: int = Field(default=5, ge=1)
    # Comma-separated or JSON list of trusted reverse-proxy IPs/CIDRs (e.g. Caddy).
    trusted_proxies: str = ""

    @property
    def trusted_proxy_set(self) -> frozenset[str]:
        return frozenset(p.strip() for p in self.trusted_proxies.split(",") if p.strip())

    # PostgreSQL connection budget (see docs/architecture.md, "Connection budget").
    # API process (async engine):      max connections = pool_size + max_overflow
    # Each Celery child (sync engine): max connections = pool_size + max_overflow
    db_api_pool_size: int = Field(default=5, ge=1)
    db_api_max_overflow: int = Field(default=5, ge=0)
    db_worker_pool_size: int = Field(default=1, ge=1)
    db_worker_max_overflow: int = Field(default=1, ge=0)
    db_pool_timeout_seconds: int = Field(default=30, ge=1)
    db_pool_recycle_seconds: int = Field(default=1800, ge=30)
    # In serverless runtimes (e.g. Vercel), NullPool avoids exhausting DB max_connections.
    db_use_null_pool: bool = Field(default_factory=lambda: bool(os.getenv("VERCEL")))

    @property
    def allowed_origins_list(self) -> list[str]:
        """Return normalized allowed browser origins for CORS and Origin checks."""
        origins: list[str] = []
        raw_items = [self.frontend_url, *self.additional_cors_origins.split(",")]
        vercel_url = os.getenv("VERCEL_URL", "").strip()
        if vercel_url:
            raw_items.append(f"https://{vercel_url}")
        for item in raw_items:
            cleaned = item.strip().rstrip("/")
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
        return origins

    @property
    def is_supabase_transaction_pooler(self) -> bool:
        """Return True when DATABASE_URL targets Supabase's Supavisor transaction pooler (6543)."""
        url = make_url(self.database_url)
        host = (url.host or "").lower()
        return url.port == 6543 or "pooler.supabase.com" in host

    @property
    def should_use_null_pool(self) -> bool:
        """Use NullPool in serverless runtimes or behind an external transaction pooler."""
        return self.db_use_null_pool or self.is_supabase_transaction_pooler

    @property
    def async_database_config(self) -> tuple[str, dict[str, Any]]:
        """Normalize DATABASE_URL for asyncpg, SSL, and Supabase Supavisor pooler."""
        url = make_url(self.database_url)
        if url.drivername in {"postgres", "postgresql", "postgresql+psycopg"}:
            url = url.set(drivername="postgresql+asyncpg")

        host = (url.host or "").lower()
        is_supabase = host.endswith(".supabase.com") or host.endswith(".supabase.co")
        query = dict(url.query)
        connect_args: dict[str, Any] = {}

        sslmode = query.pop("sslmode", None)
        query.pop("channel_binding", None)
        if sslmode == "disable":
            connect_args["ssl"] = False
        elif sslmode in {"require", "verify-ca", "verify-full"} or is_supabase:
            connect_args["ssl"] = "require"

        if self.is_supabase_transaction_pooler:
            # Supavisor transaction pooling (port 6543) does not support prepared statements.
            connect_args["statement_cache_size"] = 0
            connect_args["prepared_statement_cache_size"] = 0

        normalized = url.set(query=query).render_as_string(hide_password=False)
        return normalized, connect_args

    @property
    def sync_database_url(self) -> str:
        """Same database as ``database_url``, using the synchronous psycopg driver.

        Derived from the single DATABASE_URL (which names the asyncpg driver) so the two
        URLs can never drift apart. Used only by Celery/cron tasks via ``app.db.sync_session``.
        """
        url = make_url(self.database_url).set(drivername="postgresql+psycopg")
        host = (url.host or "").lower()
        is_supabase = host.endswith(".supabase.com") or host.endswith(".supabase.co")
        if is_supabase and "sslmode" not in url.query:
            query = dict(url.query)
            query["sslmode"] = "require"
            url = url.set(query=query)
        return url.render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
