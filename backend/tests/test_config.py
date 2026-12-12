"""Settings, secret handling, and the PostgreSQL connection budget (docs/architecture.md)."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
SECRET_FIELDS = {
    "APP_SECRET_KEY": "secret",
    "ENCRYPTION_KEY": "key",
    "POSTGRES_PASSWORD": "password",
}
REQUIRED = {
    "APP_SECRET_KEY": "x" * 32,
    "ENCRYPTION_KEY": "y" * 32,
    "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
    "REDIS_URL": "redis://localhost:6379/0",
}


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """No inherited settings: tests build Settings explicitly and ignore any .env file."""
    for name in list(REQUIRED) + [
        "APP_ENV",
        "COOKIE_SECURE",
        "FRONTEND_URL",
        "PROBE_REGION",
    ]:
        monkeypatch.delenv(name, raising=False)
    for name in (
        "DB_API_POOL_SIZE",
        "DB_API_MAX_OVERFLOW",
        "DB_WORKER_POOL_SIZE",
        "DB_WORKER_MAX_OVERFLOW",
        "DB_POOL_TIMEOUT_SECONDS",
        "DB_POOL_RECYCLE_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _settings(env: pytest.MonkeyPatch, **overrides: str) -> Settings:
    for name, value in {**REQUIRED, **overrides}.items():
        env.setenv(name, value)
    return Settings(_env_file=None)


@pytest.mark.parametrize("missing", sorted(REQUIRED))
def test_missing_required_setting_fails_fast(clean_env: pytest.MonkeyPatch, missing: str) -> None:
    for name, value in REQUIRED.items():
        if name != missing:
            clean_env.setenv(name, value)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)
    assert missing.lower() in str(error.value)


def test_secure_defaults(clean_env: pytest.MonkeyPatch) -> None:
    settings = _settings(clean_env)
    assert settings.cookie_secure is True
    assert settings.app_env == "development"


def test_secrets_are_not_exposed_by_repr(clean_env: pytest.MonkeyPatch) -> None:
    settings = _settings(clean_env)
    assert REQUIRED["APP_SECRET_KEY"] not in repr(settings)
    assert REQUIRED["ENCRYPTION_KEY"] not in repr(settings)


def test_unrelated_environment_variables_are_ignored(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("POSTGRES_PASSWORD", "only-for-docker-compose")
    assert _settings(clean_env).app_env == "development"


def test_sync_database_url_swaps_driver_and_keeps_special_characters(
    clean_env: pytest.MonkeyPatch,
) -> None:
    settings = _settings(
        clean_env, DATABASE_URL="postgresql+asyncpg://user:p%40ss%2Fw%3Ard@db:5432/app"
    )
    sync_url = settings.sync_database_url
    assert sync_url.startswith("postgresql+psycopg://")
    assert "p%40ss%2Fw%3Ard" in sync_url
    assert sync_url.endswith("@db:5432/app")


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("DB_API_POOL_SIZE", "0"),
        ("DB_WORKER_POOL_SIZE", "0"),
        ("DB_API_MAX_OVERFLOW", "-1"),
        ("DB_POOL_TIMEOUT_SECONDS", "0"),
        ("DB_POOL_RECYCLE_SECONDS", "10"),
    ],
)
def test_invalid_pool_settings_are_rejected(
    clean_env: pytest.MonkeyPatch, name: str, bad: str
) -> None:
    with pytest.raises(ValidationError):
        _settings(clean_env, **{name: bad})


def _compose_values() -> tuple[int, int]:
    compose = (REPO_ROOT / "infrastructure" / "docker-compose.yml").read_text()
    max_connections = int(re.search(r"max_connections=(\d+)", compose).group(1))
    concurrency = int(re.search(r"--concurrency=\$\{WORKER_CONCURRENCY:-(\d+)\}", compose).group(1))
    return max_connections, concurrency


def test_default_pool_settings_fit_the_connection_budget(clean_env: pytest.MonkeyPatch) -> None:
    """Mirrors the formula in docs/architecture.md: API + worker + reserve <= max_connections."""
    settings = _settings(clean_env)
    max_connections, concurrency = _compose_values()
    api_processes, reserved = 1, 10  # one uvicorn process; migrate, psql, backups, superuser
    total = (
        api_processes * (settings.db_api_pool_size + settings.db_api_max_overflow)
        + concurrency * (settings.db_worker_pool_size + settings.db_worker_max_overflow)
        + reserved
    )
    assert max_connections == 100
    assert total == 28
    assert total <= max_connections


def test_env_example_defaults_match_settings_defaults(clean_env: pytest.MonkeyPatch) -> None:
    settings = _settings(clean_env)
    example = dict(re.findall(r"^([A-Z_]+)=(.*)$", (REPO_ROOT / ".env.example").read_text(), re.M))
    assert int(example["DB_API_POOL_SIZE"]) == settings.db_api_pool_size
    assert int(example["DB_API_MAX_OVERFLOW"]) == settings.db_api_max_overflow
    assert int(example["DB_WORKER_POOL_SIZE"]) == settings.db_worker_pool_size
    assert int(example["DB_WORKER_MAX_OVERFLOW"]) == settings.db_worker_max_overflow
    assert int(example["WORKER_CONCURRENCY"]) == _compose_values()[1]


def test_env_example_contains_only_placeholder_secrets() -> None:
    example = dict(re.findall(r"^([A-Z_]+)=(.*)$", (REPO_ROOT / ".env.example").read_text(), re.M))
    for name in SECRET_FIELDS:
        assert example[name].startswith("replace-with-"), f"{name} must be a placeholder"
    test_url = example["TEST_DATABASE_URL"]
    assert "replace-with-" in test_url
    assert test_url.split("/")[-1] == "evidentapi_test"
    assert example["ALLOW_TEST_DB_RESET"] == "0"


def test_real_env_files_are_git_ignored() -> None:
    ignored = (REPO_ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in ignored
    assert "!.env.example" in ignored
