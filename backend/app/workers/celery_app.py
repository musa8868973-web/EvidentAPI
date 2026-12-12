"""Celery application and Beat schedule (sync workers only)."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "evidentapi",
    broker=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "schedule-due-monitors": {
            "task": "app.workers.tasks.schedule_due_monitors_task",
            "schedule": 15.0,
        },
        "recover-expired-leases": {
            "task": "app.workers.tasks.recover_expired_leases_task",
            "schedule": 30.0,
        },
        "process-outbox-events": {
            "task": "app.workers.tasks.process_outbox_events_task",
            "schedule": 10.0,
        },
        "deliver-alert-events": {
            "task": "app.workers.tasks.deliver_alert_events_task",
            "schedule": 15.0,
        },
    },
)
