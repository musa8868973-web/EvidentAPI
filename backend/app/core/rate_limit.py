"""Redis-backed rate limiting and trusted-proxy client IP extraction."""

from __future__ import annotations

import ipaddress
import time
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Protocol

import redis.asyncio as aioredis
from fastapi import Request
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.exceptions import RateLimitError, ServiceUnavailableError


class AsyncRateLimitStore(Protocol):
    """Minimal async Redis subset needed for fixed-window rate limiting."""

    async def incr(self, key: str) -> int: ...
    async def expire(self, key: str, seconds: int) -> bool: ...
    async def ttl(self, key: str) -> int: ...


class InMemoryRateLimitStore:
    """Process-local fixed-window store when REDIS_URL=memory:// (serverless fallback)."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[int, float]] = {}

    async def incr(self, key: str) -> int:
        now = time.monotonic()
        count, expires_at = self._entries.get(key, (0, now + 60.0))
        if expires_at <= now:
            count = 0
            expires_at = now + 60.0
        count += 1
        self._entries[key] = (count, expires_at)
        return count

    async def expire(self, key: str, seconds: int) -> bool:
        count, _ = self._entries.get(key, (0, 0.0))
        self._entries[key] = (count, time.monotonic() + seconds)
        return True

    async def ttl(self, key: str) -> int:
        entry = self._entries.get(key)
        if not entry:
            return -1
        remaining = int(entry[1] - time.monotonic())
        return max(0, remaining)


@lru_cache
def get_memory_rate_limit_store() -> InMemoryRateLimitStore:
    return InMemoryRateLimitStore()


@lru_cache
def get_redis_client() -> aioredis.Redis:
    """Lazily create the shared async Redis client."""
    return aioredis.from_url(get_settings().redis_url, decode_responses=True)


async def get_redis() -> AsyncIterator[AsyncRateLimitStore]:
    """FastAPI dependency yielding Redis or the explicit memory:// fallback store."""
    redis_url = get_settings().redis_url
    if redis_url.startswith("memory://"):
        yield get_memory_rate_limit_store()
        return
    yield get_redis_client()


def _is_trusted_proxy(ip: str, trusted_proxies: frozenset[str]) -> bool:
    if ip in trusted_proxies:
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for entry in trusted_proxies:
        if "/" in entry:
            try:
                if addr in ipaddress.ip_network(entry, strict=False):
                    return True
            except ValueError:
                continue
    return False


def extract_client_ip(request: Request, trusted_proxies: frozenset[str]) -> str:
    """Return the client IP, honoring ``X-Forwarded-For`` only from trusted proxies."""
    peer_ip = request.client.host if request.client and request.client.host else "unknown"
    if peer_ip == "unknown" or not _is_trusted_proxy(peer_ip, trusted_proxies):
        return peer_ip

    xff = request.headers.get("x-forwarded-for")
    if not xff:
        return peer_ip

    # Walk right-to-left skipping trusted proxies; return the first untrusted client IP.
    hops = [part.strip() for part in xff.split(",") if part.strip()]
    for hop in reversed(hops):
        if not _is_trusted_proxy(hop, trusted_proxies):
            return hop
    return hops[0] if hops else peer_ip


async def enforce_rate_limit(
    store: AsyncRateLimitStore,
    *,
    key: str,
    limit: int,
    window_seconds: int = 60,
) -> None:
    """Increment the rate-limit counter; fail closed (503) if Redis is unavailable."""
    try:
        count = await store.incr(key)
        if count == 1:
            await store.expire(key, window_seconds)
        if count > limit:
            ttl = await store.ttl(key)
            retry_after = ttl if isinstance(ttl, int) and ttl > 0 else window_seconds
            raise RateLimitError(
                "Too many requests. Please try again later.",
                retry_after=retry_after,
            )
    except (RedisError, OSError) as exc:
        raise ServiceUnavailableError(
            "Authentication rate-limiting service is temporarily unavailable."
        ) from exc
