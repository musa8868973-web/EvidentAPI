"""Independent probe agent tests (Module 2.6)."""

from __future__ import annotations

import json

import httpx
import pytest

from agents.agent import execute_leased_job, run_once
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
