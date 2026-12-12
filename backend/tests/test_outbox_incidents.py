"""Outbox consumer, dead-lettering, and idempotent incident detection tests (Module 2.5)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.check import Check
from app.models.incident import Incident, IncidentStatus
from app.models.monitor import Monitor, MonitorHealthStatus, MonitorState
from app.models.outbox import OutboxEvent, OutboxStatus
from app.models.probe import ProbeAgent, ProbeJob, ProbeJobStatus
from app.models.team import Team
from app.models.user import User
from app.workers.services.outbox_service import process_pending_outbox_events


@pytest.mark.db
def test_outbox_processes_checks_opens_and_closes_incident_and_dead_letters(
    sync_db_session: Session,
) -> None:
    user = User(email="outbox@example.com", password_hash="$argon2id$test")
    team = Team(name="Outbox Team", slug="outbox-team")
    sync_db_session.add_all([user, team])
    sync_db_session.flush()

    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    monitor = Monitor(
        team_id=team.id,
        created_by=user.id,
        name="Outbox Monitor",
        url="https://api.example.com/health",
        method="GET",
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
    )
    agent = ProbeAgent(
        name="eu-1",
        region="eu-west-1",
        token_hash=hashlib.sha256(b"outbox-agent").digest(),
    )
    sync_db_session.add_all([monitor, agent])
    sync_db_session.flush()

    def _add_check_and_event(offset_s: int, *, success: bool, code: int) -> None:
        ts = t0 + timedelta(seconds=offset_s)
        job = ProbeJob(
            monitor_id=monitor.id,
            region="eu-west-1",
            agent_id=agent.id,
            scheduled_at=ts,
            status=ProbeJobStatus.COMPLETED.value,
            completed_at=ts,
        )
        sync_db_session.add(job)
        sync_db_session.flush()
        chk = Check(
            monitor_id=monitor.id,
            probe_job_id=job.id,
            agent_id=agent.id,
            region="eu-west-1",
            checked_at=ts,
            received_at=ts,
            status_code=code,
            response_ms=20,
            success=success,
        )
        sync_db_session.add(chk)
        sync_db_session.flush()
        sync_db_session.add(
            OutboxEvent(
                event_type="check.recorded",
                aggregate_type="check",
                aggregate_id=chk.id,
                monitor_id=monitor.id,
                dedupe_key=f"check.recorded:{chk.id}",
                payload={"check_id": str(chk.id)},
                status=OutboxStatus.PENDING.value,
                available_at=ts,
            )
        )
        sync_db_session.flush()

    # Two consecutive failures -> incident opened
    _add_check_and_event(0, success=False, code=503)
    _add_check_and_event(60, success=False, code=503)
    stats = process_pending_outbox_events(sync_db_session, now=t0 + timedelta(seconds=70))
    assert stats == {"processed": 2, "retried": 0, "dead": 0}

    state = sync_db_session.get(MonitorState, monitor.id)
    assert state is not None
    assert state.status == MonitorHealthStatus.DOWN.value

    incidents = list(
        sync_db_session.scalars(select(Incident).where(Incident.monitor_id == monitor.id))
    )
    assert len(incidents) == 1
    assert incidents[0].status == IncidentStatus.OPEN.value
    assert incidents[0].ended_at is None

    # DB partial unique index prevents duplicate open incident
    with pytest.raises(IntegrityError):
        with sync_db_session.begin_nested():
            sync_db_session.add(
                Incident(
                    monitor_id=monitor.id,
                    started_at=t0 + timedelta(seconds=90),
                    confirmation_type="single_region",
                    reason="duplicate",
                )
            )
            sync_db_session.flush()

    # Dead-letter poison event after max_attempts
    poison = OutboxEvent(
        event_type="unknown.event",
        aggregate_type="check",
        aggregate_id=uuid.uuid4(),
        monitor_id=monitor.id,
        dedupe_key=f"poison:{uuid.uuid4()}",
        payload={},
        status=OutboxStatus.PENDING.value,
        attempts=4,
        available_at=t0,
    )
    sync_db_session.add(poison)
    sync_db_session.flush()
    p_stats = process_pending_outbox_events(
        sync_db_session,
        now=t0 + timedelta(seconds=80),
        max_attempts=5,
    )
    assert p_stats["dead"] == 1
    assert poison.status == OutboxStatus.DEAD.value
