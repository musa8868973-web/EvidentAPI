"""Scheduler and lease-recovery tests (Module 2.3)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.monitor import Monitor
from app.models.probe import ProbeAgent, ProbeJob, ProbeJobStatus
from app.models.team import Team
from app.models.user import User
from app.workers.services.scheduler_service import (
    compute_next_run_at,
    recover_expired_leases,
    schedule_due_monitors,
)


def test_compute_next_run_at_skips_stale_backlog() -> None:
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    now = datetime(2026, 12, 11, 10, 5, 10, tzinfo=UTC)
    nxt = compute_next_run_at(scheduled_at=t0, interval_seconds=60, now=now)
    assert nxt == datetime(2026, 12, 11, 10, 6, tzinfo=UTC)
    assert nxt > now


@pytest.mark.db
def test_schedule_due_monitors_is_idempotent_and_recovers_expired_leases(
    sync_db_session: Session,
) -> None:
    user = User(email="sched@example.com", password_hash="$argon2id$test")
    team = Team(name="Sched Team", slug="sched-team")
    sync_db_session.add_all([user, team])
    sync_db_session.flush()

    now = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    monitor = Monitor(
        team_id=team.id,
        created_by=user.id,
        name="Due Monitor",
        url="https://api.example.com/health",
        method="GET",
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
        active=True,
        next_run_at=now,
    )
    agent = ProbeAgent(
        name="local-1",
        region="local",
        token_hash=hashlib.sha256(b"sched-agent-token").digest(),
    )
    sync_db_session.add_all([monitor, agent])
    sync_db_session.flush()

    created = schedule_due_monitors(sync_db_session, region="local", now=now)
    assert created == 1
    assert monitor.next_run_at == now + timedelta(seconds=60)

    # Re-running at the same timestamp creates 0 duplicates
    assert schedule_due_monitors(sync_db_session, region="local", now=now) == 0

    job = sync_db_session.scalar(select(ProbeJob).where(ProbeJob.monitor_id == monitor.id))
    assert job is not None

    # Lease job with 1 attempt and expire it -> requeued to pending
    job.status = ProbeJobStatus.LEASED.value
    job.agent_id = agent.id
    job.attempts = 1
    job.lease_expires_at = now - timedelta(seconds=5)
    job.lease_token_hash = hashlib.sha256(b"lease-1").digest()
    sync_db_session.flush()

    requeued, expired = recover_expired_leases(sync_db_session, now=now, max_attempts=3)
    assert (requeued, expired) == (1, 0)
    assert job.status == ProbeJobStatus.PENDING.value
    assert job.agent_id is None
    assert job.lease_token_hash is None

    # Lease job at max_attempts and expire it -> marked expired
    job.status = ProbeJobStatus.LEASED.value
    job.agent_id = agent.id
    job.attempts = 3
    job.lease_expires_at = now - timedelta(seconds=5)
    job.lease_token_hash = hashlib.sha256(b"lease-3").digest()
    sync_db_session.flush()

    requeued, expired = recover_expired_leases(sync_db_session, now=now, max_attempts=3)
    assert (requeued, expired) == (0, 1)
    assert job.status == ProbeJobStatus.EXPIRED.value
    assert job.completed_at == now
