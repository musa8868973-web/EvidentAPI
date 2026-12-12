"""Best-effort Celery broker wake-up helper for API endpoints (no app.workers imports)."""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings


def wake_worker_task(task_name: str) -> None:
    """Send a best-effort wake-up task to Redis; silently ignore broker outages."""
    try:
        broker = get_settings().redis_url
        client = Celery("evidentapi-wakeup", broker=broker)
        client.send_task(task_name)
    except Exception:
        return
