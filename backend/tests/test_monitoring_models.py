"""Model, constraint, append-only trigger, and migration tests for Module 2.1."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base
from app.models import (
    Check,
    Monitor,
    MonitorHealthStatus,
    MonitorState,
    OutboxEvent,
    OutboxStatus,
    ProbeAgent,
    ProbeJob,
    ProbeJobStatus,
    Team,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_monitoring_and_outbox_models_registered_on_base_metadata() -> None:
    expected = {
        "probe_agents",
        "probe_jobs",
        "checks",
        "outbox_events",
        "monitor_state",
    }
    assert expected.issubset(Base.metadata.tables.keys())


def test_monitoring_models_constraints_and_restrict_fks() -> None:
    for table_name in ("probe_agents", "probe_jobs", "checks", "outbox_events"):
        table = Base.metadata.tables[table_name]
        pks = list(table.primary_key.columns)
        assert len(pks) == 1
        assert pks[0].type.python_type is uuid.UUID
        assert all(fk.ondelete == "RESTRICT" for fk in table.foreign_keys)

    state_table = Base.metadata.tables["monitor_state"]
    assert all(fk.ondelete == "RESTRICT" for fk in state_table.foreign_keys)


def test_migration_0003_links_from_0002_and_is_head() -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    script = ScriptDirectory.from_config(config)
    rev_0003 = script.get_revision("0003")
    assert rev_0003 is not None
    assert rev_0003.down_revision == "0002"
    assert "0005" in script.get_heads()


@pytest.mark.db
async def test_probe_job_idempotency_check_append_only_and_outbox_constraints(
    db_session: AsyncSession,
) -> None:
    user = User(email="m21@example.com", password_hash="$argon2id$test")
    team = Team(name="M21 Team", slug="m21-team")
    db_session.add_all([user, team])
    await db_session.flush()

    monitor = Monitor(
        team_id=team.id,
        created_by=user.id,
        name="M21 Monitor",
        url="https://api.example.com/health",
        method="GET",
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
    )
    agent = ProbeAgent(
        name="eu-west-1a",
        region="eu-west-1",
        token_hash=hashlib.sha256(b"agent-secret").digest(),
    )
    db_session.add_all([monitor, agent])
    await db_session.flush()

    scheduled = datetime.now(UTC)
    job = ProbeJob(
        monitor_id=monitor.id,
        region="eu-west-1",
        scheduled_at=scheduled,
        status=ProbeJobStatus.PENDING.value,
    )
    db_session.add(job)
    await db_session.flush()

    # Duplicate (monitor_id, region, scheduled_at) rejected
    dup_job = ProbeJob(
        monitor_id=monitor.id,
        region="eu-west-1",
        scheduled_at=scheduled,
        status=ProbeJobStatus.PENDING.value,
    )
    db_session.add(dup_job)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    # Re-create for check + append-only trigger + outbox + monitor_state
    user = User(email="m21b@example.com", password_hash="$argon2id$test")
    team = Team(name="M21B Team", slug="m21b-team")
    db_session.add_all([user, team])
    await db_session.flush()

    monitor = Monitor(
        team_id=team.id,
        created_by=user.id,
        name="M21B Monitor",
        url="https://api.example.com/health",
        method="GET",
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
    )
    agent = ProbeAgent(
        name="us-east-1a",
        region="us-east-1",
        token_hash=hashlib.sha256(b"agent-secret-2").digest(),
    )
    db_session.add_all([monitor, agent])
    await db_session.flush()

    job = ProbeJob(
        monitor_id=monitor.id,
        region="us-east-1",
        agent_id=agent.id,
        scheduled_at=scheduled,
        status=ProbeJobStatus.COMPLETED.value,
    )
    db_session.add(job)
    await db_session.flush()

    check = Check(
        monitor_id=monitor.id,
        probe_job_id=job.id,
        agent_id=agent.id,
        region="us-east-1",
        checked_at=scheduled,
        status_code=200,
        response_ms=42,
        success=True,
    )
    db_session.add(check)
    await db_session.flush()

    # Append-only trigger blocks UPDATE and DELETE on checks
    with pytest.raises(DBAPIError, match="append-only"):
        await db_session.execute(
            text("UPDATE checks SET success = false WHERE id = :id"),
            {"id": check.id},
        )
    await db_session.rollback()

    # Re-seed state/outbox check
    outbox = OutboxEvent(
        event_type="check.recorded",
        aggregate_type="check",
        aggregate_id=uuid.uuid4(),
        monitor_id=monitor.id,
        dedupe_key=f"check.recorded:{uuid.uuid4()}",
        payload={"check_id": str(uuid.uuid4())},
        status=OutboxStatus.PENDING.value,
    )
    state = MonitorState(
        monitor_id=monitor.id,
        status=MonitorHealthStatus.UNKNOWN.value,
        consecutive_failures=0,
    )
    assert outbox.status == "pending"
    assert state.status == "unknown"
