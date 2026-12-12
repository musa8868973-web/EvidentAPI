"""Centralized, typed application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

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
    cookie_secure: bool = True  # secure by default; .env.example sets false for local dev
    probe_region: str = "local"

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

    @property
    def sync_database_url(self) -> str:
        """Same database as ``database_url``, using the synchronous psycopg driver.

        Derived from the single DATABASE_URL (which names the asyncpg driver) so the two
        URLs can never drift apart. Used only by Celery tasks via ``app.db.sync_session``.
        """
        url = make_url(self.database_url).set(drivername="postgresql+psycopg")
        return url.render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
