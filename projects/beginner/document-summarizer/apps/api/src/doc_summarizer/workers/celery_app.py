"""Celery app entry point. Reused by api, worker, and beat services."""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from doc_summarizer.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "doc_summarizer",
    broker=_settings.celery_broker_url,
    backend=_settings.celery_result_backend,
    include=["doc_summarizer.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_max_tasks_per_child=200,
    broker_connection_retry_on_startup=True,
)

# Locked decision D12: weekly retention purge.
celery_app.conf.beat_schedule = {
    "purge-expired-data-weekly": {
        "task": "doc_summarizer.workers.tasks.purge_expired_data",
        "schedule": crontab(hour=2, minute=0, day_of_week=0),  # Sunday 02:00 UTC
    },
}
