"""Probe agent runner. Executes jobs strictly via SSRF-safe HTTPS requests."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from agents.client import ControlPlaneClient
from agents.config import AgentConfig
from agents.ssrf import (
    AgentResponseTooLargeError,
    AgentSSRFBlockedError,
    ResolverFn,
    default_dns_resolver,
    safe_http_request,
)


async def execute_leased_job(
    job: dict[str, Any],
    *,
    resolver: ResolverFn = default_dns_resolver,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Execute one leased monitoring job and return a control-plane result payload."""
    checked_at = datetime.now(UTC).isoformat()
    req_config = job.get("request_config") or {}
    headers = dict(req_config.get("headers") or {})
    body = req_config.get("body")
    content = body.encode("utf-8") if isinstance(body, str) else None
    expected_codes = set(job.get("expected_status_codes") or [200])

    start = time.monotonic()
    try:
        res = await safe_http_request(
            method=str(job["method"]),
            url=str(job["url"]),
            headers=headers,
            content=content,
            timeout_ms=int(job["timeout_ms"]),
            resolver=resolver,
            transport=transport,
        )
        elapsed_ms = max(0, int((time.monotonic() - start) * 1000))
        success = res.status_code in expected_codes
        return {
            "lease_token": job["lease_token"],
            "checked_at": checked_at,
            "status_code": res.status_code,
            "response_ms": elapsed_ms,
            "success": success,
            "error_code": None if success else "unexpected_status",
            "error_message": None if success else f"Unexpected HTTP status {res.status_code}",
        }
    except AgentSSRFBlockedError as exc:
        return {
            "lease_token": job["lease_token"],
            "checked_at": checked_at,
            "status_code": None,
            "response_ms": None,
            "success": False,
            "error_code": "ssrf_blocked",
            "error_message": str(exc)[:500],
        }
    except AgentResponseTooLargeError as exc:
        return {
            "lease_token": job["lease_token"],
            "checked_at": checked_at,
            "status_code": None,
            "response_ms": None,
            "success": False,
            "error_code": "response_too_large",
            "error_message": str(exc)[:500],
        }
    except httpx.TimeoutException:
        elapsed_ms = max(0, int((time.monotonic() - start) * 1000))
        return {
            "lease_token": job["lease_token"],
            "checked_at": checked_at,
            "status_code": None,
            "response_ms": elapsed_ms,
            "success": False,
            "error_code": "timeout",
            "error_message": "Target request timed out.",
        }
    except httpx.HTTPError as exc:
        return {
            "lease_token": job["lease_token"],
            "checked_at": checked_at,
            "status_code": None,
            "response_ms": None,
            "success": False,
            "error_code": "network_error",
            "error_message": str(exc)[:500],
        }


async def run_once(
    client: ControlPlaneClient,
    *,
    resolver: ResolverFn = default_dns_resolver,
    probe_transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Lease, execute, and submit one batch of jobs."""
    await client.heartbeat()
    jobs = await client.lease_jobs()
    submitted = 0
    for job in jobs:
        result = await execute_leased_job(
            job,
            resolver=resolver,
            transport=probe_transport,
        )
        await client.submit_result(str(job["job_id"]), result)
        submitted += 1
    return submitted


async def run_loop(config: AgentConfig) -> None:
    """Continuous outbound-only agent polling loop."""
    async with ControlPlaneClient(config) as client:
        while True:
            await run_once(client)
            await asyncio.sleep(config.poll_interval_seconds)
