"""Asynchronous job submission and execution.

One ledger (``ai_jobs``) for every long-running operation. Celery is the default
backend; ``JOB_BACKEND=inline`` runs the same code path in a worker thread for
single-process development and tests.
"""

from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import session_scope
from app.core.security import utcnow
from app.models.ai import AiJob
from app.models.base import JobStatus

logger = logging.getLogger("athena.jobs")
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="athena-job")

JOB_KINDS = {
    "lesson_generation",
    "document_structuring",
    "translation",
    "audio_generation",
    "simplified_explanation",
    "transcript_generation",
    "diagram_generation",
    "chat_translation",
}

# A teacher waiting to see their lesson must not sit behind a two-language
# translation of somebody else's lesson. Batch work gets its own queue and its own
# worker; everything a person is watching for stays on the interactive queue.
BATCH_KINDS = {"translation"}
INTERACTIVE_QUEUE = "athena"
BATCH_QUEUE = "athena-batch"


def queue_for(kind: str) -> str:
    return BATCH_QUEUE if kind in BATCH_KINDS else INTERACTIVE_QUEUE


def submit(
    db: Session,
    *,
    kind: str,
    payload: dict[str, Any],
    school_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    idempotency_key: str | None = None,
    dispatch_now: bool = True,
) -> AiJob:
    if kind not in JOB_KINDS:
        raise ValueError(f"Unknown job kind '{kind}'")

    job = AiJob(
        school_id=school_id,
        kind=kind,
        status=JobStatus.QUEUED.value,
        task_name=kind,
        input=payload,
        created_by=user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        idempotency_key=idempotency_key,
    )
    db.add(job)
    db.flush()
    # Commit before any worker can pick the job up.
    db.commit()

    if dispatch_now:
        dispatch(job.id, job.school_id)
    return job


def enqueue(background, job: AiJob) -> None:
    """Schedule a job to run after the response has been sent."""
    background.add_task(dispatch, str(job.id), str(job.school_id) if job.school_id else None)


def dispatch(job_id: uuid.UUID | str, school_id: uuid.UUID | str | None = None) -> None:
    """Hand a job to the configured backend.

    ``school_id`` travels with the id so the worker can restore the tenant
    context *before* reading the job row - RLS would otherwise hide it.
    """
    job_id = str(job_id)
    school = str(school_id) if school_id else None
    if settings.job_backend == "sync":
        # Deterministic execution inside the request. Used by the test suite and
        # by single-process demos; never in production.
        execute_job(job_id, school)
        return
    if settings.job_backend == "celery":
        try:
            from app.workers.tasks import run_job

            queue = queue_for(_kind_of(job_id, school) or "")
            run_job.apply_async(args=[job_id, school], queue=queue)
            return
        except Exception as exc:  # pragma: no cover - broker unavailable
            logger.warning("Celery dispatch failed (%s); falling back to a local worker thread", exc)
    _executor.submit(execute_job, job_id, school)


def _kind_of(job_id: str, school: str | None) -> str | None:
    """Look up the job kind so it can be routed to the right queue."""
    try:
        with session_scope(school_id=school) as db:
            job = db.get(AiJob, uuid.UUID(job_id))
            return job.kind if job else None
    except Exception:  # noqa: BLE001
        return None


def execute_job(job_id: str, school_id: str | None = None) -> dict[str, Any]:
    """Run one job. Safe to call twice: a finished job is not re-executed."""
    from app.services import pipeline

    with session_scope(school_id=school_id) as db:
        job = db.get(AiJob, uuid.UUID(job_id))
        if job is None:
            logger.warning("job %s not found", job_id)
            return {"status": "missing"}

        if job.status in {JobStatus.SUCCEEDED.value, JobStatus.FAILED.value, JobStatus.CANCELLED.value}:
            return {"status": job.status, "skipped": True}

        # The job row is already visible (the session was opened with the
        # tenant context); keep the acting user for audit attribution.
        from app.core.db import set_tenant_context

        set_tenant_context(
            db,
            school_id=str(job.school_id) if job.school_id else None,
            user_id=str(job.created_by) if job.created_by else None,
        )

        job.status = JobStatus.RUNNING.value
        job.started_at = utcnow()
        job.attempts += 1
        db.flush()

        try:
            handler = pipeline.HANDLERS.get(job.kind)
            if handler is None:
                raise RuntimeError(f"No handler registered for job kind '{job.kind}'")
            result = handler(db, job) or {}
            job.status = JobStatus.SUCCEEDED.value
            job.progress = 100
            job.result = {**(job.result or {}), **result}
            job.finished_at = utcnow()
            db.flush()
            return {"status": "succeeded", **result}
        except Exception as exc:  # noqa: BLE001 - job boundary
            logger.exception("job %s failed", job_id)
            db.rollback()
            job = db.get(AiJob, uuid.UUID(job_id))
            if job is not None:
                job.status = JobStatus.FAILED.value
                job.error_code = getattr(exc, "code", "job_failed")
                job.error_message = str(exc)[:1000]
                job.finished_at = utcnow()
                db.flush()
            return {"status": "failed", "error": str(exc)}


def list_jobs(
    db: Session,
    *,
    school_id: uuid.UUID | None = None,
    kind: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[AiJob]:
    query = select(AiJob).order_by(AiJob.created_at.desc())
    if school_id is not None:
        query = query.where(AiJob.school_id == school_id)
    if kind:
        query = query.where(AiJob.kind == kind)
    if status:
        query = query.where(AiJob.status == status)
    return list(db.scalars(query.limit(limit)).all())

