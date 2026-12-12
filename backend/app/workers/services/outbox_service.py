"""Synchronous transactional outbox consumer and idempotent incident processor."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.domain.incident_policy import ConfirmationPolicy, evaluate_monitor_history
from app.domain.monitor_state import CheckSample
from app.models.alert import AlertEventType
from app.models.check import Check
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.monitor import Monitor, MonitorState
from app.models.outbox import OutboxEvent, OutboxStatus
from app.workers.services.alert_delivery_service import enqueue_alerts_for_incident


def process_pending_outbox_events(
    session: Session,
    *,
    now: datetime,
    batch_size: int = 50,
    lease_seconds: int = 60,
    max_attempts: int = 5,
    policy: ConfirmationPolicy | None = None,
) -> dict[str, int]:
    """Claim and process pending or lease-expired outbox events idempotently."""
    claim_stmt = (
        select(OutboxEvent)
        .where(
            or_(
                and_(
                    OutboxEvent.status == OutboxStatus.PENDING.value,
                    OutboxEvent.available_at <= now,
                ),
                and_(
                    OutboxEvent.status == OutboxStatus.PROCESSING.value,
                    OutboxEvent.locked_until.is_not(None),
                    OutboxEvent.locked_until < now,
                ),
            )
        )
        .order_by(OutboxEvent.available_at.asc())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    events = list(session.scalars(claim_stmt).all())
    processed = 0
    retried = 0
    dead = 0

    for event in events:
        event.status = OutboxStatus.PROCESSING.value
        event.attempts += 1
        event.locked_until = now + timedelta(seconds=lease_seconds)
        session.flush()

        try:
            with session.begin_nested():
                _handle_event(session, event=event, now=now, policy=policy)
            event.status = OutboxStatus.PROCESSED.value
            event.processed_at = now
            event.locked_until = None
            event.last_error = None
            processed += 1
        except Exception as exc:
            event.locked_until = None
            event.last_error = str(exc)[:500]
            if event.attempts >= max_attempts:
                event.status = OutboxStatus.DEAD.value
                dead += 1
            else:
                backoff_s = min(300, 10 * event.attempts)
                event.status = OutboxStatus.PENDING.value
                event.available_at = now + timedelta(seconds=backoff_s)
                retried += 1

    session.flush()
    return {"processed": processed, "retried": retried, "dead": dead}


def _handle_event(
    session: Session,
    *,
    event: OutboxEvent,
    now: datetime,
    policy: ConfirmationPolicy | None,
) -> None:
    if event.event_type != "check.recorded":
        raise ValueError(f"Unsupported outbox event_type: {event.event_type}")
    _reconcile_monitor_state_and_incidents(
        session,
        monitor_id=event.monitor_id,
        now=now,
        policy=policy or ConfirmationPolicy(),
    )


def _reconcile_monitor_state_and_incidents(
    session: Session,
    *,
    monitor_id: uuid.UUID,
    now: datetime,
    policy: ConfirmationPolicy,
) -> None:
    monitor = session.scalar(
        select(Monitor).where(Monitor.id == monitor_id).with_for_update()
    )
    if monitor is None:
        raise ValueError(f"Monitor {monitor_id} not found")

    open_incident = session.scalar(
        select(Incident).where(Incident.monitor_id == monitor_id, Incident.ended_at.is_(None))
    )
    last_closed = session.scalar(
        select(Incident)
        .where(Incident.monitor_id == monitor_id, Incident.ended_at.is_not(None))
        .order_by(Incident.ended_at.desc())
        .limit(1)
    )

    checks_stmt = select(Check).where(Check.monitor_id == monitor_id)
    if last_closed is not None and last_closed.ended_at is not None:
        checks_stmt = checks_stmt.where(Check.checked_at > last_closed.ended_at)

    recent_desc = list(
        session.scalars(checks_stmt.order_by(Check.checked_at.desc(), Check.id.desc()).limit(200))
    )
    checks = list(reversed(recent_desc))
    samples = [
        CheckSample(
            check_id=c.id,
            region=c.region,
            checked_at=c.checked_at,
            success=c.success,
            status_code=c.status_code,
            error_code=c.error_code,
        )
        for c in checks
    ]

    result = evaluate_monitor_history(
        samples,
        policy=policy,
        interval_seconds=monitor.interval_seconds,
        now=now,
        initial_timestamp=monitor.created_at,
    )

    state = session.get(MonitorState, monitor_id)
    if state is None:
        state = MonitorState(
            monitor_id=monitor_id,
            status=result.state.status.value,
            consecutive_failures=result.state.consecutive_failures,
            last_check_id=result.state.last_check_id,
            last_checked_at=result.state.last_checked_at,
            status_changed_at=result.state.status_changed_at,
        )
        session.add(state)
    else:
        state.status = result.state.status.value
        state.consecutive_failures = result.state.consecutive_failures
        state.last_check_id = result.state.last_check_id
        state.last_checked_at = result.state.last_checked_at
        state.status_changed_at = result.state.status_changed_at

    if open_incident is None and result.open_incident is not None:
        new_incident = Incident(
            monitor_id=monitor_id,
            started_at=result.open_incident.started_at,
            ended_at=None,
            severity=IncidentSeverity.MAJOR.value,
            status=IncidentStatus.OPEN.value,
            confirmation_type=result.open_incident.confirmation_type.value,
            opened_by_check_id=result.open_incident.opened_by_check_id,
            reason=result.open_incident.reason,
            confirmed_regions=list(result.open_incident.confirmed_regions),
        )
        session.add(new_incident)
        session.flush()
        enqueue_alerts_for_incident(
            session,
            incident=new_incident,
            monitor=monitor,
            event_type=AlertEventType.OPENED,
            now=now,
        )
    elif open_incident is not None and result.open_incident is None:
        closed_match = result.closed_incidents[-1] if result.closed_incidents else None
        open_incident.ended_at = closed_match.ended_at if closed_match else now
        open_incident.closed_by_check_id = (
            closed_match.closed_by_check_id if closed_match else result.state.last_check_id
        )
        open_incident.status = IncidentStatus.RESOLVED.value
        enqueue_alerts_for_incident(
            session,
            incident=open_incident,
            monitor=monitor,
            event_type=AlertEventType.RESOLVED,
            now=now,
        )

    session.flush()
