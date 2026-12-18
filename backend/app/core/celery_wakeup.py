"""Best-effort Celery broker wake-up helper for API endpoints (no app.workers imports)."""

from __future__ import annotations

import os

from app.core.config import get_settings


def wake_worker_task(task_name: str) -> None:
    """Send a best-effort wake-up task to Redis; no-op in serverless or without Redis."""
    if os.getenv("VERCEL"):
        return
    try:
        broker = get_settings().redis_url
        if not broker or broker.startswith("memory://"):
            return
        from celery import Celery

        client = Celery("evidentapi-wakeup", broker=broker)
        client.send_task(task_name)
    except Exception:
        return
