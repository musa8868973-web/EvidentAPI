"""Synchronous worker-side alert enqueueing, cooldown checks, and webhook/email delivery."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from datetime import datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.encryption import KeyRing
from app.models.alert import (
    AlertChannel,
    AlertChannelType,
    AlertDeliveryStatus,
    AlertEvent,
    AlertEventType,
    AlertRule,
)
from app.models.incident import Incident
from app.models.monitor import Monitor
from app.monitoring.ssrf_guard import safe_http_request


class EmailSender(Protocol):
    """Abstract email delivery interface (SMTP deferred until provider configuration)."""

    def send(self, *, to_email: str, subject: str, body: str) -> None: ...


class NullEmailSender:
    """Default no-op sender when SMTP is not configured."""

    def send(self, *, to_email: str, subject: str, body: str) -> None:
        del to_email, subject, body
        raise RuntimeError("SMTP email provider is not configured yet.")


def sign_webhook_payload(secret: str, body: bytes) -> str:
    """Compute ``sha256=<hex>`` HMAC signature for outbound webhook verification."""
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def enqueue_alerts_for_incident(
    session: Session,
    *,
    incident: Incident,
    monitor: Monitor,
    event_type: AlertEventType,
    now: datetime,
) -> int:
    """Enqueue deduplicated AlertEvents for matching active rules respecting cooldowns."""
    rules_stmt = (
        select(AlertRule, AlertChannel)
        .join(AlertChannel, AlertChannel.id == AlertRule.alert_channel_id)
        .where(
            AlertRule.team_id == monitor.team_id,
            AlertRule.active.is_(True),
            AlertChannel.active.is_(True),
            or_(AlertRule.monitor_id.is_(None), AlertRule.monitor_id == monitor.id),
        )
    )
    rows = session.execute(rules_stmt).all()
    enqueued = 0

    for rule, channel in rows:
        if event_type == AlertEventType.OPENED and not rule.notify_on_open:
            continue
        if event_type == AlertEventType.RESOLVED and not rule.notify_on_resolve:
            continue

        if rule.cooldown_seconds > 0:
            cutoff = now - timedelta(seconds=rule.cooldown_seconds)
            recent = session.scalar(
                select(AlertEvent.id)
                .where(
                    AlertEvent.alert_channel_id == channel.id,
                    AlertEvent.event_type == event_type.value,
                    AlertEvent.status == AlertDeliveryStatus.SENT.value,
                    AlertEvent.sent_at.is_not(None),
                    AlertEvent.sent_at >= cutoff,
                )
                .limit(1)
            )
            if recent is not None:
                continue

        stmt = (
            pg_insert(AlertEvent)
            .values(
                incident_id=incident.id,
                alert_channel_id=channel.id,
                event_type=event_type.value,
                status=AlertDeliveryStatus.PENDING.value,
                attempts=0,
                next_attempt_at=now,
            )
            .on_conflict_do_nothing(
                index_elements=["incident_id", "alert_channel_id", "event_type"],
            )
        )
        res = session.execute(stmt)
        if res.rowcount:
            enqueued += 1

    session.flush()
    return enqueued


def deliver_pending_alert_events(
    session: Session,
    *,
    keyring: KeyRing,
    now: datetime,
    email_sender: EmailSender | None = None,
    max_attempts: int = 5,
    batch_size: int = 50,
) -> dict[str, int]:
    """Deliver pending AlertEvents with bounded retries; failures never crash callers."""
    stmt = (
        select(AlertEvent, AlertChannel, Incident, Monitor)
        .join(AlertChannel, AlertChannel.id == AlertEvent.alert_channel_id)
        .join(Incident, Incident.id == AlertEvent.incident_id)
        .join(Monitor, Monitor.id == Incident.monitor_id)
        .where(
            and_(
                AlertEvent.status == AlertDeliveryStatus.PENDING.value,
                AlertEvent.next_attempt_at <= now,
            )
        )
        .order_by(AlertEvent.next_attempt_at.asc())
        .limit(batch_size)
        .with_for_update(of=AlertEvent, skip_locked=True)
    )
    rows = session.execute(stmt).all()
    sender = email_sender or NullEmailSender()
    sent = 0
    retried = 0
    failed = 0

    for event, channel, incident, monitor in rows:
        event.attempts += 1
        aad = f"alert_channel:{channel.id}:config".encode()
        try:
            config = keyring.decrypt_json(channel.config_ciphertext, associated_data=aad)
            _dispatch_single(
                channel_type=channel.type,
                config=config,
                event=event,
                incident=incident,
                monitor=monitor,
                email_sender=sender,
            )
            event.status = AlertDeliveryStatus.SENT.value
            event.sent_at = now
            event.last_error = None
            sent += 1
        except Exception as exc:
            event.last_error = str(exc)[:500]
            if event.attempts >= max_attempts:
                event.status = AlertDeliveryStatus.FAILED.value
                failed += 1
            else:
                event.next_attempt_at = now + timedelta(seconds=min(600, 30 * event.attempts))
                retried += 1

    session.flush()
    return {"sent": sent, "retried": retried, "failed": failed}


def _dispatch_single(
    *,
    channel_type: str,
    config: dict[str, Any],
    event: AlertEvent,
    incident: Incident,
    monitor: Monitor,
    email_sender: EmailSender,
) -> None:
    if channel_type == AlertChannelType.EMAIL.value:
        email_sender.send(
            to_email=str(config["email"]),
            subject=f"[EvidentAPI] Incident {event.event_type}: {monitor.name}",
            body=(
                f"Monitor: {monitor.name} ({monitor.url})\n"
                f"Event: {event.event_type}\n"
                f"Reason: {incident.reason}\n"
                f"Started: {incident.started_at.isoformat()}\n"
            ),
        )
        return

    if channel_type == AlertChannelType.WEBHOOK.value:
        webhook_url = str(config["webhook_url"])
        if not webhook_url.lower().startswith("https://"):
            raise ValueError("Webhook URL must use https://.")
        secret = str(config["webhook_secret"])
        body_dict = {
            "event_id": str(event.id),
            "event_type": event.event_type,
            "incident_id": str(incident.id),
            "monitor_id": str(monitor.id),
            "monitor_name": monitor.name,
            "severity": incident.severity,
            "status": incident.status,
            "reason": incident.reason,
            "started_at": incident.started_at.isoformat(),
            "ended_at": incident.ended_at.isoformat() if incident.ended_at else None,
        }
        body = json.dumps(body_dict, separators=(",", ":"), sort_keys=True).encode("utf-8")
        sig = sign_webhook_payload(secret, body)
        res = asyncio.run(
            safe_http_request(
                method="POST",
                url=webhook_url,
                headers={
                    "Content-Type": "application/json",
                    "X-EvidentAPI-Signature": sig,
                    "X-EvidentAPI-Event": event.event_type,
                },
                content=body,
                timeout_ms=10000,
                max_redirects=0,
            )
        )
        if res.status_code < 200 or res.status_code >= 300:
            raise RuntimeError(f"Webhook returned HTTP {res.status_code}")
        return

    raise ValueError(f"Unsupported alert channel type: {channel_type}")
