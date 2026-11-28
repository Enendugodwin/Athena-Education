"""Celery tasks. Thin wrappers - the logic lives in ``app.services``."""

from __future__ import annotations

import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger("athena.worker")


@celery_app.task(name="athena.run_job", bind=True, max_retries=0)
def run_job(self, job_id: str, school_id: str | None = None) -> dict:
    from app.services.jobs import execute_job

    logger.info("worker picked up job %s", job_id)
    return execute_job(job_id, school_id)


@celery_app.task(name="athena.maintenance.purge_expired_tokens")
def purge_expired_tokens() -> dict:
    """Remove expired refresh tokens. Scheduled hourly via celery beat."""
    from sqlalchemy import delete

    from app.core.db import owner_session
    from app.core.security import utcnow
    from app.models.identity import RefreshToken

    with owner_session() as db:
        result = db.execute(delete(RefreshToken).where(RefreshToken.expires_at < utcnow()))
    return {"deleted": result.rowcount if result.rowcount else 0}
