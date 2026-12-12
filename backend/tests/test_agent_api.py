"""Agent API authentication, leasing, idempotent submission, and outbox tests (Module 2.4)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import KeyRing
from app.core.exceptions import AuthenticationError
from app.models.check import Check
from app.models.monitor import Monitor
from app.models.outbox import OutboxEvent
from app.models.probe import ProbeAgent, ProbeJob, ProbeJobStatus
from app.models.team import Team
from app.models.user import User
from app.services.agent_service import hash_agent_secret, parse_agent_bearer
from app.services.monitor_service import monitor_request_config_aad


def test_parse_agent_bearer_validates_format() -> None:
    aid = uuid.uuid4()
    parsed_id, raw = parse_agent_bearer(f"Bearer {aid}.secret-part")
    assert parsed_id == aid
    assert raw == f"{aid}.secret-part"

    for bad in (None, "", "Basic abc", "Bearer missing-dot", f"Bearer {aid}.", "Bearer bad.sec"):
        with pytest.raises(AuthenticationError):
            parse_agent_bearer(bad)


@pytest.mark.db
async def test_agent_lease_submit_idempotency_conflict_and_heartbeat(
    app: FastAPI,
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    user = User(email="ag@example.com", password_hash="$argon2id$test")
    team = Team(name="Agent Team", slug="agent-team")
    db_session.add_all([user, team])
    await db_session.flush()

    monitor_id = uuid.uuid4()
    keyring = KeyRing.from_settings()
    ct = keyring.encrypt_json(
        {"headers": {"X-Api-Key": "secret-123"}},
        associated_data=monitor_request_config_aad(monitor_id),
    )
    monitor = Monitor(
        id=monitor_id,
        team_id=team.id,
        created_by=user.id,
        name="Agent Target",
        url="https://api.example.com/v1",
        method="GET",
        request_config_ciphertext=ct,
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
        active=True,
    )
    agent_eu_id = uuid.uuid4()
    eu_token = f"{agent_eu_id}.eu-secret-xyz"
    agent_eu = ProbeAgent(
        id=agent_eu_id,
        name="eu-probe",
        region="eu-west-1",
        token_hash=hash_agent_secret(eu_token),
        active=True,
    )
    agent_us_id = uuid.uuid4()
    us_token = f"{agent_us_id}.us-secret-xyz"
    agent_us = ProbeAgent(
        id=agent_us_id,
        name="us-probe",
        region="us-east-1",
        token_hash=hash_agent_secret(us_token),
        active=True,
    )
    db_session.add_all([monitor, agent_eu, agent_us])
    await db_session.flush()

    now = datetime.now(UTC)
    job = ProbeJob(
        monitor_id=monitor.id,
        region="eu-west-1",
        scheduled_at=now,
        status=ProbeJobStatus.PENDING.value,
    )
    db_session.add(job)
    await db_session.commit()

    # Heartbeat
    hb = await client.post(
        "/api/v1/agent/heartbeat",
        json={"agent_version": "1.0.0"},
        headers={"Authorization": f"Bearer {eu_token}"},
    )
    assert hb.status_code == 200
    assert hb.json()["region"] == "eu-west-1"

    # US agent cannot lease EU job
    us_lease = await client.post(
        "/api/v1/agent/jobs/lease",
        json={"max_jobs": 5, "lease_seconds": 60},
        headers={"Authorization": f"Bearer {us_token}"},
    )
    assert us_lease.status_code == 200
    assert us_lease.json()["jobs"] == []

    # EU agent leases EU job and receives decrypted request_config
    eu_lease = await client.post(
        "/api/v1/agent/jobs/lease",
        json={"max_jobs": 5, "lease_seconds": 60},
        headers={"Authorization": f"Bearer {eu_token}"},
    )
    assert eu_lease.status_code == 200
    jobs = eu_lease.json()["jobs"]
    assert len(jobs) == 1
    lease_token = jobs[0]["lease_token"]
    assert jobs[0]["request_config"]["headers"]["X-Api-Key"] == "secret-123"

    # Wrong lease token -> 403
    bad_sub = await client.post(
        f"/api/v1/agent/jobs/{job.id}/result",
        json={
            "lease_token": "wrong-lease-token-123456",
            "checked_at": now.isoformat(),
            "status_code": 200,
            "response_ms": 25,
            "success": True,
        },
        headers={"Authorization": f"Bearer {eu_token}"},
    )
    assert bad_sub.status_code == 403

    # Valid submission -> 201 + Check + OutboxEvent
    payload = {
        "lease_token": lease_token,
        "checked_at": now.isoformat(),
        "status_code": 200,
        "response_ms": 25,
        "success": True,
    }
    sub1 = await client.post(
        f"/api/v1/agent/jobs/{job.id}/result",
        json=payload,
        headers={"Authorization": f"Bearer {eu_token}"},
    )
    assert sub1.status_code == 201
    assert sub1.json()["duplicate"] is False

    # Identical retry -> 200 idempotent
    sub2 = await client.post(
        f"/api/v1/agent/jobs/{job.id}/result",
        json=payload,
        headers={"Authorization": f"Bearer {eu_token}"},
    )
    assert sub2.status_code == 200
    assert sub2.json()["duplicate"] is True
    assert sub2.json()["check_id"] == sub1.json()["check_id"]

    # Conflicting payload for same job -> 409
    conflict = await client.post(
        f"/api/v1/agent/jobs/{job.id}/result",
        json={**payload, "success": False, "status_code": 500},
        headers={"Authorization": f"Bearer {eu_token}"},
    )
    assert conflict.status_code == 409

    # Outbox event created atomically
    checks = (await db_session.execute(select(Check))).scalars().all()
    events = (await db_session.execute(select(OutboxEvent))).scalars().all()
    assert len(checks) == 1
    assert len(events) == 1
    assert events[0].dedupe_key == f"check.recorded:{checks[0].id}"
    assert timedelta(seconds=1) > timedelta(0)
