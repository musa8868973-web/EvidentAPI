"""Independent probe agent tests (Module 2.6)."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from agents import agent as agent_module
from agents.agent import (
    compute_backoff_seconds,
    execute_leased_job,
    run_loop,
    run_once,
)
from agents.agent import main as agent_main
from agents.client import ControlPlaneClient
from agents.config import AgentConfig


def test_agent_config_enforces_https_by_default() -> None:
    with pytest.raises(ValueError, match="https://"):
        AgentConfig(api_base_url="http://control.example.com", agent_token="id.secret")

    cfg = AgentConfig(api_base_url="https://control.example.com", agent_token="id.secret")
    assert cfg.api_base_url == "https://control.example.com"


async def test_execute_leased_job_blocks_ssrf_and_checks_status_code() -> None:
    job_ok = {
        "job_id": "job-1",
        "url": "https://api.example.com/health",
        "method": "GET",
        "expected_status_codes": [200],
        "timeout_ms": 5000,
        "lease_token": "lease-tok-1",
    }
    res_ok = await execute_leased_job(
        job_ok,
        resolver=lambda _h, _p: ["93.184.216.34"],
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, text="ok")),
    )
    assert res_ok["success"] is True
    assert res_ok["status_code"] == 200

    job_ssrf = {
        **job_ok,
        "url": "http://169.254.169.254/latest/meta-data/",
    }
    res_ssrf = await execute_leased_job(job_ssrf)
    assert res_ssrf["success"] is False
    assert res_ssrf["error_code"] == "ssrf_blocked"


async def test_run_once_leases_executes_and_retries_transient_submit_error() -> None:
    submit_calls = 0

    def _cp_handler(request: httpx.Request) -> httpx.Response:
        nonlocal submit_calls
        assert request.headers["authorization"] == "Bearer id.secret"
        if request.url.path == "/api/v1/agent/heartbeat":
            return httpx.Response(200, json={"agent_id": "id", "region": "eu"})
        if request.url.path == "/api/v1/agent/jobs/lease":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "job_id": "job-99",
                            "url": "https://api.example.com/v1",
                            "method": "GET",
                            "expected_status_codes": [200],
                            "timeout_ms": 5000,
                            "lease_token": "lease-99",
                        }
                    ]
                },
            )
        if request.url.path == "/api/v1/agent/jobs/job-99/result":
            submit_calls += 1
            if submit_calls == 1:
                return httpx.Response(503, json={"detail": "retry"})
            body = json.loads(request.content.decode())
            assert body["success"] is True
            return httpx.Response(201, json={"check_id": "chk-1", "duplicate": False})
        raise AssertionError(f"Unexpected path {request.url.path}")

    cfg = AgentConfig(
        api_base_url="https://control.example.com",
        agent_token="id.secret",
        max_submit_retries=2,
    )
    async with ControlPlaneClient(cfg, transport=httpx.MockTransport(_cp_handler)) as client:
        count = await run_once(
            client,
            resolver=lambda _h, _p: ["93.184.216.34"],
            probe_transport=httpx.MockTransport(lambda _r: httpx.Response(200, text="ok")),
        )
    assert count == 1
    assert submit_calls == 2


def test_compute_backoff_seconds_is_exponential_and_capped() -> None:
    assert compute_backoff_seconds(0, base_seconds=5.0) == 5.0
    assert compute_backoff_seconds(1, base_seconds=5.0) == 5.0
    assert compute_backoff_seconds(2, base_seconds=5.0) == 10.0
    assert compute_backoff_seconds(3, base_seconds=5.0) == 20.0
    assert compute_backoff_seconds(10, base_seconds=5.0, max_seconds=60.0) == 60.0


async def test_run_loop_recovers_after_transient_errors_and_stops_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = AgentConfig(
        api_base_url="https://control.example.com",
        agent_token="id.secret",
        poll_interval_seconds=0.01,
    )
    stop_event = asyncio.Event()
    calls = 0
    delays: list[float] = []

    async def _fake_run_once(_client: ControlPlaneClient) -> int:
        nonlocal calls
        calls += 1
        if calls <= 2:
            raise httpx.ConnectError("transient network failure")
        stop_event.set()
        return 1

    async def _fake_wait(event: asyncio.Event, delay_seconds: float) -> None:
        delays.append(delay_seconds)
        if event.is_set():
            return

    monkeypatch.setattr(agent_module, "run_once", _fake_run_once)
    monkeypatch.setattr(agent_module, "_wait_or_stop", _fake_wait)

    await run_loop(cfg, stop_event=stop_event, max_backoff_seconds=1.0)
    assert calls == 3
    assert delays[:2] == [0.01, 0.02]


async def test_run_once_continues_after_individual_job_submit_error() -> None:
    submitted_ids: list[str] = []

    def _cp_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/agent/heartbeat":
            return httpx.Response(200, json={"agent_id": "id", "region": "eu"})
        if request.url.path == "/api/v1/agent/jobs/lease":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "job_id": "job-1",
                            "url": "https://api.example.com/1",
                            "method": "GET",
                            "expected_status_codes": [200],
                            "timeout_ms": 5000,
                            "lease_token": "lease-1",
                        },
                        {
                            "job_id": "job-2",
                            "url": "https://api.example.com/2",
                            "method": "GET",
                            "expected_status_codes": [200],
                            "timeout_ms": 5000,
                            "lease_token": "lease-2",
                        },
                    ]
                },
            )
        if request.url.path == "/api/v1/agent/jobs/job-1/result":
            return httpx.Response(409, json={"detail": "lease expired"})
        if request.url.path == "/api/v1/agent/jobs/job-2/result":
            submitted_ids.append("job-2")
            return httpx.Response(201, json={"check_id": "chk-2", "duplicate": False})
        raise AssertionError(f"Unexpected path {request.url.path}")

    cfg = AgentConfig(
        api_base_url="https://control.example.com",
        agent_token="id.secret",
        max_submit_retries=1,
    )
    async with ControlPlaneClient(cfg, transport=httpx.MockTransport(_cp_handler)) as client:
        count = await run_once(
            client,
            resolver=lambda _h, _p: ["93.184.216.34"],
            probe_transport=httpx.MockTransport(lambda _r: httpx.Response(200, text="ok")),
        )
    assert count == 1
    assert submitted_ids == ["job-2"]


def test_agent_entrypoint_fails_cleanly_without_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENT_API_URL", raising=False)
    monkeypatch.delenv("AGENT_TOKEN", raising=False)
    assert agent_main() == 1


def test_python_m_agents_agent_module_invocation() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"AGENT_API_URL", "AGENT_TOKEN", "AGENT_ALLOW_INSECURE_HTTP"}
    }
    proc = subprocess.run(
        [sys.executable, "-m", "agents.agent"],
        cwd=backend_dir,
        env=clean_env,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 1
    assert "Invalid probe agent configuration" in proc.stderr
