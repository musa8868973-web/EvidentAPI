"""Vercel Cron serverless entrypoint replacing Celery Beat for periodic tasks."""

import hmac
import sys
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, status

BACKEND_DIR = str(Path(__file__).resolve().parents[1] / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.core.config import get_settings  # noqa: E402
from app.core.encryption import KeyRing  # noqa: E402
from app.db.sync_session import sync_session  # noqa: E402
from app.workers.services.alert_delivery_service import (  # noqa: E402
    deliver_pending_alert_events,
)
from app.workers.services.outbox_service import process_pending_outbox_events  # noqa: E402
from app.workers.services.scheduler_service import (  # noqa: E402
    recover_expired_leases,
    schedule_due_monitors,
)

app = FastAPI(title="EvidentAPI Serverless Cron", openapi_url=None, docs_url=None)


@app.get("/api/cron")
def run_cron_tick(authorization: str | None = Header(default=None)) -> dict[str, object]:
    """Execute one bounded maintenance tick (leases, scheduling, outbox, alerts)."""
    settings = get_settings()
    expected = settings.cron_secret.get_secret_value()
    if not expected or not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized.")
    provided = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized.")

    now = datetime.now(UTC)
    keyring = KeyRing.from_settings(settings)
    with sync_session() as session:
        requeued, expired = recover_expired_leases(session, now=now)
        scheduled = schedule_due_monitors(session, region=settings.probe_region, now=now)
        outbox_stats = process_pending_outbox_events(session, now=now)
        alert_stats = deliver_pending_alert_events(session, keyring=keyring, now=now)
        session.commit()

    return {
        "status": "ok",
        "requeued_leases": requeued,
        "expired_leases": expired,
        "scheduled_jobs": scheduled,
        "outbox": outbox_stats,
        "alerts": alert_stats,
    }
