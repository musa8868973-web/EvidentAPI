"""Incident management API, RBAC, acknowledgement, and timeline tests (Phase 3.1)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_csrf_token, generate_session_token, hash_session_token
from app.models.check import Check
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.monitor import Monitor
from app.models.probe import ProbeAgent, ProbeJob, ProbeJobStatus
from app.models.team import Team, TeamMember, TeamRole
from app.models.user import AuthSession, User

ORIGIN_HEADER = {"Origin": "http://localhost:5173"}


async def _seed_session(
    db: AsyncSession, *, email: str
) -> tuple[User, dict[str, str], dict[str, str]]:
    user = User(email=email, password_hash="$argon2id$test")
    db.add(user)
    await db.flush()
    raw = generate_session_token()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(raw),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db.add(session)
    await db.flush()
    settings = get_settings()
    csrf = create_csrf_token(settings.app_secret_key.get_secret_value(), session.id)
    return (
        user,
        {settings.session_cookie_name: raw, settings.csrf_cookie_name: csrf},
        {**ORIGIN_HEADER, "X-CSRF-Token": csrf},
    )


@pytest.mark.db
async def test_incident_list_acknowledge_timeline_and_isolation(
    app: FastAPI,
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin, admin_cookies, admin_headers = await _seed_session(db_session, email="inc_a@example.com")
    member, member_cookies, member_headers = await _seed_session(
        db_session, email="inc_m@example.com"
    )
    outsider, outsider_cookies, _ = await _seed_session(db_session, email="inc_o@example.com")

    team = Team(name="Inc Team", slug="inc-team")
    db_session.add(team)
    await db_session.flush()
    db_session.add_all(
        [
            TeamMember(team_id=team.id, user_id=admin.id, role=TeamRole.ADMIN.value),
            TeamMember(team_id=team.id, user_id=member.id, role=TeamRole.MEMBER.value),
        ]
    )
    monitor = Monitor(
        team_id=team.id,
        created_by=admin.id,
        name="Inc Monitor",
        url="https://api.example.com/health",
        method="GET",
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
    )
    agent = ProbeAgent(
        name="eu-1",
        region="eu-west-1",
        token_hash=hashlib.sha256(b"inc-agent").digest(),
    )
    db_session.add_all([monitor, agent])
    await db_session.flush()

    t0 = datetime.now(UTC) - timedelta(minutes=5)
    job = ProbeJob(
        monitor_id=monitor.id,
        region="eu-west-1",
        agent_id=agent.id,
        scheduled_at=t0,
        status=ProbeJobStatus.COMPLETED.value,
    )
    db_session.add(job)
    await db_session.flush()
    chk = Check(
        monitor_id=monitor.id,
        probe_job_id=job.id,
        agent_id=agent.id,
        region="eu-west-1",
        checked_at=t0,
        received_at=t0,
        status_code=503,
        response_ms=30,
        success=False,
    )
    db_session.add(chk)
    await db_session.flush()

    inc = Incident(
        monitor_id=monitor.id,
        started_at=t0,
        severity=IncidentSeverity.MAJOR.value,
        status=IncidentStatus.OPEN.value,
        confirmation_type="single_region",
        opened_by_check_id=chk.id,
        reason="Unexpected HTTP status 503",
        confirmed_regions=["eu-west-1"],
    )
    db_session.add(inc)
    await db_session.commit()

    # Member can list and view timeline, cannot acknowledge
    client.cookies.clear()
    client.cookies.update(member_cookies)
    assert len((await client.get(f"/api/v1/teams/{team.id}/incidents")).json()) == 1
    tl = await client.get(f"/api/v1/teams/{team.id}/incidents/{inc.id}/timeline")
    assert tl.status_code == 200
    assert len(tl.json()["checks"]) == 1
    assert (
        await client.post(
            f"/api/v1/teams/{team.id}/incidents/{inc.id}/acknowledge",
            headers=member_headers,
        )
    ).status_code == 403

    # Outsider gets 404
    client.cookies.clear()
    client.cookies.update(outsider_cookies)
    assert (await client.get(f"/api/v1/teams/{team.id}/incidents/{inc.id}")).status_code == 404

    # Admin acknowledges idempotently
    client.cookies.clear()
    client.cookies.update(admin_cookies)
    ack1 = await client.post(
        f"/api/v1/teams/{team.id}/incidents/{inc.id}/acknowledge",
        headers=admin_headers,
    )
    assert ack1.status_code == 200
    assert ack1.json()["status"] == "acknowledged"
    ack2 = await client.post(
        f"/api/v1/teams/{team.id}/incidents/{inc.id}/acknowledge",
        headers=admin_headers,
    )
    assert ack2.status_code == 200
    assert outsider.id != admin.id
