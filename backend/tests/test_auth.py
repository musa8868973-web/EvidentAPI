"""Authentication, session, CSRF, Origin, and rate-limiting tests (Module 1.2)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI, Request
from pydantic import ValidationError
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import RateLimitError, ServiceUnavailableError
from app.core.rate_limit import enforce_rate_limit, extract_client_ip, get_redis
from app.core.security import (
    create_csrf_token,
    generate_session_token,
    hash_password,
    hash_session_token,
    is_valid_request_origin,
    validate_password_policy,
    verify_csrf_token,
    verify_password,
)
from app.models.user import AuthSession, User
from app.schemas.auth import RegisterRequest


class InMemoryRateLimitStore:
    """Minimal async Redis test double for rate-limit unit and integration tests."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._ttls: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self._counts[key] = self._counts.get(key, 0) + 1
        return self._counts[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self._ttls[key] = seconds
        return True

    async def ttl(self, key: str) -> int:
        return self._ttls.get(key, -1)


# --- Unit Tests (no DB required) ---


def test_password_policy_enforces_12_to_128_chars_and_non_blank() -> None:
    validate_password_policy("a" * 12)
    validate_password_policy("a" * 128)

    with pytest.raises(ValueError):
        validate_password_policy("a" * 11)
    with pytest.raises(ValueError):
        validate_password_policy("a" * 129)
    with pytest.raises(ValueError):
        validate_password_policy(" " * 16)


def test_register_schema_normalizes_email_and_rejects_short_password() -> None:
    req = RegisterRequest(email="  Alice@Example.COM ", password="ValidPassword123!")
    assert req.email == "alice@example.com"

    with pytest.raises(ValidationError):
        RegisterRequest(email="alice@example.com", password="short")


def test_session_token_hashing_is_deterministic_32_byte_sha256() -> None:
    raw = generate_session_token()
    digest = hash_session_token(raw)
    assert len(digest) == 32
    assert digest == hash_session_token(raw)
    assert raw.encode("utf-8") != digest


def test_csrf_token_is_session_bound_and_hmac_verified() -> None:
    secret = "test-secret-key-at-least-32-bytes"
    session_a = uuid.uuid4()
    session_b = uuid.uuid4()
    token = create_csrf_token(secret, session_a)

    assert verify_csrf_token(
        secret_key=secret,
        session_id=session_a,
        cookie_token=token,
        header_token=token,
    )
    assert not verify_csrf_token(
        secret_key=secret,
        session_id=session_b,
        cookie_token=token,
        header_token=token,
    )
    assert not verify_csrf_token(
        secret_key=secret,
        session_id=session_a,
        cookie_token=token,
        header_token=token + "tamper",
    )
    assert not verify_csrf_token(
        secret_key=secret,
        session_id=session_a,
        cookie_token=token,
        header_token=None,
    )


def test_strict_origin_validation() -> None:
    allowed = "http://localhost:5173"
    assert is_valid_request_origin(
        origin_header="http://localhost:5173",
        referer_header=None,
        allowed_frontend_url=allowed,
    )
    assert is_valid_request_origin(
        origin_header=None,
        referer_header="http://localhost:5173/login",
        allowed_frontend_url=allowed,
    )
    assert not is_valid_request_origin(
        origin_header="https://evil.example.com",
        referer_header=None,
        allowed_frontend_url=allowed,
    )
    assert not is_valid_request_origin(
        origin_header=None,
        referer_header=None,
        allowed_frontend_url=allowed,
    )


async def test_redis_rate_limiter_blocks_after_limit() -> None:
    store = InMemoryRateLimitStore()
    for _ in range(3):
        await enforce_rate_limit(store, key="rl:test", limit=3, window_seconds=60)

    with pytest.raises(RateLimitError) as exc:
        await enforce_rate_limit(store, key="rl:test", limit=3, window_seconds=60)
    assert exc.value.retry_after == 60


async def test_redis_failure_fails_closed_with_service_unavailable() -> None:
    class FailingRedisStore:
        async def incr(self, key: str) -> int:
            raise RedisConnectionError("redis down")

        async def expire(self, key: str, seconds: int) -> bool:
            return False

        async def ttl(self, key: str) -> int:
            return -1

    with pytest.raises(ServiceUnavailableError):
        await enforce_rate_limit(FailingRedisStore(), key="rl:test", limit=5, window_seconds=60)


def test_trusted_proxy_client_ip_extraction() -> None:
    def _make_request(peer: str, xff: str | None) -> Request:
        headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/auth/login",
            "headers": headers,
            "client": (peer, 12345),
        }
        return Request(scope)

    # Untrusted peer cannot spoof X-Forwarded-For
    req_spoofed = _make_request("198.51.100.10", "1.2.3.4")
    assert extract_client_ip(req_spoofed, frozenset({"127.0.0.1"})) == "198.51.100.10"
    assert extract_client_ip(req_spoofed, frozenset()) == "198.51.100.10"

    # Trusted proxy (exact IP or CIDR) honors rightmost untrusted X-Forwarded-For hop
    req_proxied = _make_request("172.18.0.5", "203.0.113.9, 172.18.0.2")
    assert extract_client_ip(req_proxied, frozenset({"172.18.0.0/16"})) == "203.0.113.9"


def test_argon2id_hash_and_verify() -> None:
    argon2 = pytest.importorskip("argon2")
    assert argon2 is not None
    pw_hash = hash_password("CorrectHorseBatteryStaple!")
    assert pw_hash.startswith("$argon2id$")
    assert verify_password("CorrectHorseBatteryStaple!", pw_hash)
    assert not verify_password("WrongPassword123!", pw_hash)


# --- Live DB + FastAPI Auth Integration Tests ---


@pytest.mark.db
async def test_register_login_me_and_logout_lifecycle(
    app: FastAPI,
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    store = InMemoryRateLimitStore()

    async def _redis_override() -> InMemoryRateLimitStore:
        return store

    app.dependency_overrides[get_redis] = _redis_override
    origin = {"Origin": "http://localhost:5173"}

    # Register
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "Alice@Example.com", "password": "StrongPassword123!"},
        headers=origin,
    )
    assert reg.status_code == 201
    assert reg.json()["email"] == "alice@example.com"
    assert "password_hash" not in reg.json()
    assert "evident_session" in reg.cookies
    assert "evident_csrf" in reg.cookies

    # Duplicate registration -> 409
    dup = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
        headers=origin,
    )
    assert dup.status_code == 409

    # /me works with session cookie
    me_res = await client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"

    # Logout without CSRF fails with 403
    bad_logout = await client.post("/api/v1/auth/logout", headers=origin)
    assert bad_logout.status_code == 403

    # Logout with CSRF succeeds and revokes session
    csrf = client.cookies.get("evident_csrf")
    logout_res = await client.post(
        "/api/v1/auth/logout",
        headers={**origin, "X-CSRF-Token": csrf or ""},
    )
    assert logout_res.status_code == 204

    # /me after logout fails with 401
    after_logout = await client.get("/api/v1/auth/me")
    assert after_logout.status_code == 401

    # Login with wrong password -> generic 401
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword123!"},
        headers=origin,
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["detail"] == "Invalid email or password."

    # Login with unknown email -> identical generic 401
    unknown_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123!"},
        headers=origin,
    )
    assert unknown_login.status_code == 401
    assert unknown_login.json()["detail"] == "Invalid email or password."

    # Login with valid credentials
    good_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "ALICE@example.com", "password": "StrongPassword123!"},
        headers=origin,
    )
    assert good_login.status_code == 200

    # Verify stored session token is a 32-byte hash, not raw token
    raw_cookie = good_login.cookies.get("evident_session")
    assert raw_cookie is not None
    sessions = (await db_session.execute(select(AuthSession))).scalars().all()
    assert any(s.token_hash == hash_session_token(raw_cookie) for s in sessions)


@pytest.mark.db
async def test_expired_session_and_rate_limit_enforcement(
    app: FastAPI,
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    store = InMemoryRateLimitStore()

    async def _redis_override() -> InMemoryRateLimitStore:
        return store

    app.dependency_overrides[get_redis] = _redis_override
    origin = {"Origin": "http://localhost:5173"}

    # Missing Origin -> 403
    no_origin = await client.post(
        "/api/v1/auth/login",
        json={"email": "x@example.com", "password": "StrongPassword123!"},
    )
    assert no_origin.status_code == 403

    # Expired session -> 401
    user = User(email="expired@example.com", password_hash="$argon2id$dummy")
    db_session.add(user)
    await db_session.flush()
    raw = generate_session_token()
    db_session.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_session_token(raw),
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    await db_session.commit()

    client.cookies.set("evident_session", raw)
    me_expired = await client.get("/api/v1/auth/me")
    assert me_expired.status_code == 401

    # Rate limit on login -> 429
    for _ in range(10):
        await client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimit@example.com", "password": "StrongPassword123!"},
            headers=origin,
        )
    limited = await client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit@example.com", "password": "StrongPassword123!"},
        headers=origin,
    )
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers

