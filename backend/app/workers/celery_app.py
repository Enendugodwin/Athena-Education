"""Celery application.

Windows note: the prefork pool is not supported, so run the worker with
``--pool=solo`` (documented in docs/DEPLOYMENT.md). The job handlers themselves
are platform independent.
"""

from __future__ import annotations

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "athena",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=settings.job_timeout_seconds,
    task_soft_time_limit=settings.job_timeout_seconds - 30,
    broker_connection_retry_on_startup=True,
    # Two queues: `athena` for work a person is waiting on, `athena-batch` for
    # translation, which can take a minute per language. Dispatch picks the queue
    # per job kind (see services/jobs.py:queue_for).
    task_default_queue="athena",
    task_routes={
        "athena.run_job": {"queue": "athena"},
    },
)
