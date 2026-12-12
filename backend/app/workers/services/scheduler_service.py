"""Synchronous scheduler and lease-recovery service for Celery workers."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.monitor import Monitor
from app.models.probe import ProbeJob, ProbeJobStatus


def compute_next_run_at(
    *,
    scheduled_at: datetime,
    interval_seconds: int,
    now: datetime,
) -> datetime:
    """Advance ``next_run_at`` past ``now`` without burst-scheduling missed backlog."""
    next_run = scheduled_at + timedelta(seconds=interval_seconds)
    if next_run <= now:
        elapsed = int((now - scheduled_at).total_seconds())
        steps = (elapsed // interval_seconds) + 1
        next_run = scheduled_at + timedelta(seconds=steps * interval_seconds)
    return next_run


def schedule_due_monitors(
    session: Session,
    *,
    region: str,
    now: datetime,
    batch_size: int = 100,
) -> int:
    """Find due active monitors with ``SKIP LOCKED`` and idempotently enqueue ProbeJobs."""
    stmt = (
        select(Monitor)
        .where(
            Monitor.active.is_(True),
            or_(Monitor.next_run_at.is_(None), Monitor.next_run_at <= now),
        )
        .order_by(Monitor.next_run_at.asc().nulls_first())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    monitors = list(session.scalars(stmt).all())
    created = 0
    truncated_now = now.replace(microsecond=0)

    for monitor in monitors:
        scheduled_at = (monitor.next_run_at or truncated_now).replace(microsecond=0)
        insert_stmt = (
            pg_insert(ProbeJob)
            .values(
                monitor_id=monitor.id,
                region=region,
                scheduled_at=scheduled_at,
                status=ProbeJobStatus.PENDING.value,
                attempts=0,
            )
            .on_conflict_do_nothing(
                index_elements=["monitor_id", "region", "scheduled_at"],
            )
        )
        result = session.execute(insert_stmt)
        if result.rowcount:
            created += 1
        monitor.next_run_at = compute_next_run_at(
            scheduled_at=scheduled_at,
            interval_seconds=monitor.interval_seconds,
            now=now,
        )

    session.flush()
    return created


def recover_expired_leases(
    session: Session,
    *,
    now: datetime,
    max_attempts: int = 3,
    batch_size: int = 100,
) -> tuple[int, int]:
    """Reclaim expired leased jobs for retry, or mark ``expired`` at max attempts."""
    stmt = (
        select(ProbeJob)
        .where(
            ProbeJob.status == ProbeJobStatus.LEASED.value,
            ProbeJob.lease_expires_at.is_not(None),
            ProbeJob.lease_expires_at < now,
        )
        .order_by(ProbeJob.lease_expires_at.asc())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    jobs = list(session.scalars(stmt).all())
    requeued = 0
    expired = 0

    for job in jobs:
        job.lease_expires_at = None
        job.lease_token_hash = None
        if job.attempts >= max_attempts:
            job.status = ProbeJobStatus.EXPIRED.value
            job.completed_at = now
            expired += 1
        else:
            job.status = ProbeJobStatus.PENDING.value
            job.agent_id = None
            requeued += 1

    session.flush()
    return requeued, expired
