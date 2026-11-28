"""AI tutor, job monitoring, provider health and language registry."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select

from app.ai.orchestrator import provider_inventory
from app.core.config import settings
from app.core.deps import (
    AdminOnly,
    CurrentPrincipal,
    DbSession,
    TeacherOrAdmin,
    require_roles,
)
from app.core.errors import NotFound
from app.models.ai import AiJob, AiProvider
from app.models.base import Capability, JobStatus, UserRole
from app.models.identity import Student
from app.models.language import Language, LanguageCapability
from app.models.learning import AccessibilityProfile
from app.models.lesson import Lesson
from app.schemas.content import TutorAskRequest
from app.schemas.platform import CapabilityUpdate
from app.services import jobs as job_service
from app.services import languages as language_service, serializers, tutor

router = APIRouter(tags=["ai"])


@router.post("/tutor/ask")
def ask_tutor(payload: TutorAskRequest, principal: CurrentPrincipal, db: DbSession) -> dict:
    profile = db.scalar(
        select(AccessibilityProfile).where(
            AccessibilityProfile.user_id == principal.user_id,
            AccessibilityProfile.is_default.is_(True),
        )
    )
    language = payload.language or principal.user.preferred_language or "en"
    lesson_id = payload.lesson_id
    if principal.role == UserRole.STUDENT.value:
        student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
        if lesson_id:
            lesson = db.get(Lesson, lesson_id)
            if lesson is None or lesson.school_id != principal.school_id_required:
                raise NotFound("Lesson not found")

    return tutor.ask(
        db,
        school_id=principal.school_id_required,
        user_id=principal.user_id,
        question=payload.question,
        lesson_id=lesson_id,
        language=language,
        reading_level=(
            "simple" if profile and (profile.simplified_language or profile.screen_reader_optimized) else payload.reading_level
        ),
        accessibility_notes=(
            {
                "captions": profile.captions_enabled,
                "aac": profile.aac_enabled,
                "screen_reader": profile.screen_reader_optimized,
            }
            if profile
            else {}
        ),
    )


# ---------------------------------------------------------------------- jobs
@router.get("/ai/jobs")
def list_jobs(
    principal: TeacherOrAdmin,
    db: DbSession,
    kind: Annotated[str | None, Query(max_length=48)] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict]:
    rows = job_service.list_jobs(
        db, school_id=principal.school_id_required, kind=kind, status=status_filter, limit=limit
    )
    return [serializers.ai_job_out(j) for j in rows]


@router.get("/ai/jobs/{job_id}")
def get_job(job_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    job = db.get(AiJob, job_id)
    if job is None:
        raise NotFound("Job not found")
    if not principal.is_platform_admin and job.school_id != principal.school_id:
        raise NotFound("Job not found")
    data = serializers.ai_job_out(job)
    if job.status == JobStatus.FAILED.value:
        data["hint"] = _job_hint(job)
    return data


def _job_hint(job: AiJob) -> str:
    if job.error_code == "provider_unavailable":
        return (
            "No provider is configured for this capability. Add the matching API key and retry, "
            "or use the in-browser alternative where one exists."
        )
    if job.error_code == "no_provider":
        return "Set OPENAI_API_KEY (or another provider) and restart the API to enable model generation."
    return "Open the job detail for the provider error message."


@router.get("/ai/providers")
def providers(principal: TeacherOrAdmin, db: DbSession) -> dict:
    stored = {p.key: p for p in db.scalars(select(AiProvider)).all()}
    rows = []
    for entry in provider_inventory():
        record = stored.get(entry["key"])
        rows.append(
            {
                **entry,
                "enabled": record.is_enabled if record else True,
                "health": record.health if record else ("ready" if entry["configured"] else "unconfigured"),
                "last_checked_at": serializers.iso(record.last_checked_at) if record else None,
                "last_error": record.last_error if record else None,
                "latency_ms": record.latency_ms if record else None,
            }
        )
    return {"ai_mode": settings.ai_mode, "providers": rows}


@router.get("/ai/usage")
def usage(principal: TeacherOrAdmin, db: DbSession) -> dict:
    school_id = principal.school_id_required
    totals = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(AiJob.input_tokens), 0),
            func.coalesce(func.sum(AiJob.output_tokens), 0),
            func.coalesce(func.sum(AiJob.cost_usd), 0.0),
            func.coalesce(func.avg(AiJob.latency_ms), 0),
        ).where(AiJob.school_id == school_id)
    ).one()
    by_kind = db.execute(
        select(AiJob.kind, func.count(), func.coalesce(func.sum(AiJob.cost_usd), 0.0))
        .where(AiJob.school_id == school_id)
        .group_by(AiJob.kind)
    ).all()
    failures = db.scalar(
        select(func.count()).select_from(AiJob).where(
            AiJob.school_id == school_id, AiJob.status == JobStatus.FAILED.value
        )
    )
    degraded = db.scalar(
        select(func.count()).select_from(AiJob).where(
            AiJob.school_id == school_id, AiJob.degraded.is_(True)
        )
    )
    return {
        "jobs": int(totals[0]),
        "input_tokens": int(totals[1]),
        "output_tokens": int(totals[2]),
        "cost_usd": round(float(totals[3]), 6),
        "average_latency_ms": int(totals[4] or 0),
        "failures": int(failures or 0),
        "degraded_jobs": int(degraded or 0),
        "by_kind": [
            {"kind": k, "jobs": int(c), "cost_usd": round(float(cost), 6)} for k, c, cost in by_kind
        ],
    }


@router.post("/ai/jobs/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_job(job_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> dict:
    job = db.get(AiJob, job_id)
    if job is None or job.school_id != principal.school_id_required:
        raise NotFound("Job not found")
    if job.status not in {JobStatus.FAILED.value, JobStatus.CANCELLED.value}:
        raise NotFound("Only failed jobs can be retried")
    job.status = JobStatus.QUEUED.value
    job.error_code = None
    job.error_message = None
    db.flush()
    job_service.dispatch(job.id, job.school_id)
    return {"job_id": str(job.id), "status": job.status}


# ------------------------------------------------------------------ languages
@router.get("/languages")
def list_languages(
    db: DbSession,
    principal: CurrentPrincipal,
    minimum_level: Annotated[str | None, Query(pattern="^(level_1|level_2|level_3)$")] = None,
) -> dict:
    languages = language_service.supported_languages(db, minimum_level=minimum_level)
    total = db.scalar(select(func.count()).select_from(Language))
    return {"total": int(total or 0), "returned": len(languages), "languages": languages}


@router.get("/languages/{code}")
def get_language(code: str, db: DbSession, principal: CurrentPrincipal) -> dict:
    overview = language_service.language_overview(db, code)
    if overview is None:
        raise NotFound("Language not in the registry")
    return overview


# --------------------------------------------------------- platform: registry
platform_router = APIRouter(prefix="/platform", tags=["platform"])


@platform_router.get("/languages")
def platform_languages(principal: AdminOnly, db: DbSession, all_languages: bool = True) -> list[dict]:
    rows = db.scalars(select(Language).order_by(Language.sort_order, Language.name)).all()
    capabilities = db.scalars(select(LanguageCapability)).all()
    grouped: dict[str, list[LanguageCapability]] = {}
    for cap in capabilities:
        grouped.setdefault(cap.language_code, []).append(cap)
    return [serializers.language_out(lang, grouped.get(lang.code, [])) for lang in rows]


@platform_router.patch("/languages/{code}/capabilities/{capability}")
def update_capability(
    code: str,
    capability: str,
    payload: CapabilityUpdate,
    principal: AdminOnly,
    db: DbSession,
) -> dict:
    if capability not in {c.value for c in Capability}:
        raise NotFound("Unknown capability")
    row = db.scalar(
        select(LanguageCapability).where(
            LanguageCapability.language_code == code, LanguageCapability.capability == capability
        )
    )
    if row is None:
        raise NotFound("Capability row not found")
    row.level = payload.level
    if payload.provider is not None:
        row.provider = payload.provider
    if payload.quality_note is not None:
        row.quality_note = payload.quality_note
    if payload.reviewer_count is not None:
        row.reviewer_count = payload.reviewer_count
    db.flush()
    return {
        "language_code": code,
        "capability": capability,
        "level": row.level,
        "provider": row.provider,
        "reviewer_count": row.reviewer_count,
    }

