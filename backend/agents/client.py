"""Authenticated HTTPS client for communicating with the EvidentAPI control plane."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from agents.config import AgentConfig


class ControlPlaneClient:
    """Pull-based HTTPS client for job leasing, result submission, and heartbeats."""

    def __init__(
        self,
        config: AgentConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = config
        kwargs: dict[str, Any] = {
            "base_url": config.api_base_url,
            "headers": {"Authorization": f"Bearer {config.agent_token}"},
            "timeout": httpx.Timeout(connect=5.0, read=15.0, write=10.0, pool=5.0),
            "trust_env": False,
            "verify": True,
        }
        if transport is not None:
            kwargs["transport"] = transport
        self._client = httpx.AsyncClient(**kwargs)

    async def __aenter__(self) -> ControlPlaneClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self._client.aclose()

    async def heartbeat(self, *, agent_version: str = "0.1.0") -> dict[str, Any]:
        res = await self._client.post(
            "/api/v1/agent/heartbeat",
            json={"agent_version": agent_version},
        )
        res.raise_for_status()
        return dict(res.json())

    async def lease_jobs(self) -> list[dict[str, Any]]:
        res = await self._client.post(
            "/api/v1/agent/jobs/lease",
            json={
                "max_jobs": self._config.max_jobs_per_lease,
                "lease_seconds": self._config.lease_seconds,
            },
        )
        res.raise_for_status()
        return list(res.json().get("jobs", []))

    async def submit_result(self, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Submit a check result with bounded retries on transient 5xx/transport errors."""
        attempts = max(1, self._config.max_submit_retries)
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                res = await self._client.post(f"/api/v1/agent/jobs/{job_id}/result", json=payload)
                if res.status_code < 500:
                    res.raise_for_status()
                    return dict(res.json())
                last_exc = httpx.HTTPStatusError(
                    f"Server error {res.status_code}",
                    request=res.request,
                    response=res,
                )
            except httpx.TransportError as exc:
                last_exc = exc

            if attempt < attempts - 1:
                await asyncio.sleep(0.1 * (attempt + 1))

        if last_exc is None:
            raise RuntimeError("Result submission failed without an exception.")
        raise last_exc
