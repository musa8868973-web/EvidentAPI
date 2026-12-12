"""Celery task definitions (sync DB sessions only)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.encryption import KeyRing
from app.db.sync_session import sync_session
from app.workers.celery_app import celery_app
from app.workers.services.alert_delivery_service import deliver_pending_alert_events
from app.workers.services.outbox_service import process_pending_outbox_events
from app.workers.services.scheduler_service import (
    recover_expired_leases,
    schedule_due_monitors,
)


@celery_app.task(name="app.workers.tasks.process_outbox_events_task")
def process_outbox_events_task() -> dict[str, int]:
    """Process pending or lease-expired outbox events."""
    now = datetime.now(UTC)
    with sync_session() as session:
        stats = process_pending_outbox_events(session, now=now)
        session.commit()
        return stats


@celery_app.task(name="app.workers.tasks.deliver_alert_events_task")
def deliver_alert_events_task() -> dict[str, int]:
    """Deliver pending email/webhook alert events with bounded retries."""
    now = datetime.now(UTC)
    keyring = KeyRing.from_settings(get_settings())
    with sync_session() as session:
        stats = deliver_pending_alert_events(session, keyring=keyring, now=now)
        session.commit()
        return stats


@celery_app.task(name="app.workers.tasks.schedule_due_monitors_task")
def schedule_due_monitors_task() -> int:
    """Enqueue ProbeJobs for due active monitors."""
    settings = get_settings()
    now = datetime.now(UTC)
    with sync_session() as session:
        count = schedule_due_monitors(session, region=settings.probe_region, now=now)
        session.commit()
        return count


@celery_app.task(name="app.workers.tasks.recover_expired_leases_task")
def recover_expired_leases_task() -> dict[str, int]:
    """Recover or expire leased ProbeJobs whose leases have timed out."""
    now = datetime.now(UTC)
    with sync_session() as session:
        requeued, expired = recover_expired_leases(session, now=now)
        session.commit()
        return {"requeued": requeued, "expired": expired}
