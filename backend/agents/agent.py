"""Probe agent runner. Executes jobs strictly via SSRF-safe HTTPS requests."""

from __future__ import annotations

import asyncio
import logging
import signal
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

logger = logging.getLogger("evidentapi.agent")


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
        job_id = str(job["job_id"])
        try:
            result = await execute_leased_job(
                job,
                resolver=resolver,
                transport=probe_transport,
            )
            await client.submit_result(job_id, result)
            submitted += 1
        except Exception as exc:
            logger.warning(
                "Failed to execute or submit leased job %s: %s",
                job_id,
                type(exc).__name__,
            )
    return submitted


def compute_backoff_seconds(
    failure_count: int,
    *,
    base_seconds: float,
    max_seconds: float = 60.0,
) -> float:
    """Compute bounded exponential backoff delay for transient polling errors."""
    if failure_count <= 0:
        return base_seconds
    return min(max_seconds, base_seconds * (2 ** (failure_count - 1)))


async def _wait_or_stop(stop_event: asyncio.Event, delay_seconds: float) -> None:
    if delay_seconds <= 0 or stop_event.is_set():
        return
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=delay_seconds)
    except TimeoutError:
        return


async def run_loop(
    config: AgentConfig,
    *,
    stop_event: asyncio.Event | None = None,
    max_backoff_seconds: float = 60.0,
) -> None:
    """Continuous outbound-only agent polling loop with exponential backoff."""
    stop = stop_event or asyncio.Event()
    failures = 0
    async with ControlPlaneClient(config) as client:
        while not stop.is_set():
            try:
                await run_once(client)
                failures = 0
                delay = config.poll_interval_seconds
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                failures += 1
                delay = compute_backoff_seconds(
                    failures,
                    base_seconds=config.poll_interval_seconds,
                    max_seconds=max_backoff_seconds,
                )
                logger.warning(
                    "Polling cycle failed (consecutive_failures=%d, retry_in=%.1fs): %s",
                    failures,
                    delay,
                    type(exc).__name__,
                )
            await _wait_or_stop(stop, delay)


def _install_signal_handlers(
    stop_event: asyncio.Event,
    loop: asyncio.AbstractEventLoop,
) -> dict[int, Any]:
    """Register SIGINT/SIGTERM handlers compatible with Linux and Windows."""
    previous: dict[int, Any] = {}

    def _handle_signal(signum: int, _frame: Any) -> None:
        logger.info("Shutdown signal (%s) received; stopping probe agent...", signum)
        loop.call_soon_threadsafe(stop_event.set)

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            previous[sig] = signal.getsignal(sig)
            signal.signal(sig, _handle_signal)
    return previous


async def _run_with_signals(config: AgentConfig) -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    previous = _install_signal_handlers(stop_event, loop)
    try:
        logger.info(
            "Starting EvidentAPI probe agent (api=%s, poll_interval=%.1fs)",
            config.api_base_url,
            config.poll_interval_seconds,
        )
        await run_loop(config, stop_event=stop_event)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        logger.info("EvidentAPI probe agent stopped cleanly.")


def main() -> int:
    """CLI entrypoint for `python -m agents.agent`."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    try:
        config = AgentConfig.from_env()
    except (KeyError, ValueError) as exc:
        logger.error("Invalid probe agent configuration: %s", exc)
        return 1

    try:
        asyncio.run(_run_with_signals(config))
    except KeyboardInterrupt:
        logger.info("EvidentAPI probe agent interrupted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
