"""Platform administration: schools, users, audit, jobs and system health."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select

from app.core.config import settings
from app.core.db import healthcheck
from app.core.deps import DbSession, PlatformAdmin
from app.core.errors import Conflict, NotFound
from app.core.security import hash_password, invite_code
from app.models.ai import AiJob, AiProvider
from app.models.base import JobStatus, UserRole
from app.models.identity import AuditLog, School, SchoolMember, Student, User
from app.models.lesson import Lesson
from app.models.resource import ResourceTransfer
from app.schemas.platform import ProviderToggle
from app.services import audit, serializers

router = APIRouter(prefix="/platform", tags=["platform"])



@router.get("/overview")
def overview(principal: PlatformAdmin, db: DbSession) -> dict:
    schools = db.scalar(select(func.count()).select_from(School))
    users = db.scalar(select(func.count()).select_from(User))
    students = db.scalar(select(func.count()).select_from(Student))
    lessons = db.scalar(select(func.count()).select_from(Lesson))
    published = db.scalar(
        select(func.count()).select_from(Lesson).where(Lesson.status == "published")
    )
    jobs = db.scalar(select(func.count()).select_from(AiJob))
    failed_jobs = db.scalar(
        select(func.count()).select_from(AiJob).where(AiJob.status == JobStatus.FAILED.value)
    )
    cost = db.scalar(select(func.coalesce(func.sum(AiJob.cost_usd), 0.0)))
    transfers = db.scalar(select(func.count()).select_from(ResourceTransfer))
    return {
        "schools": int(schools or 0),
        "users": int(users or 0),
        "students": int(students or 0),
        "lessons": {"total": int(lessons or 0), "published": int(published or 0)},
        "ai_jobs": {"total": int(jobs or 0), "failed": int(failed_jobs or 0), "cost_usd": round(float(cost or 0), 6)},
        "transfers": int(transfers or 0),
        "system": serializers.platform_status(),
    }


@router.get("/schools")
def list_schools(principal: PlatformAdmin, db: DbSession) -> list[dict]:
    rows = db.scalars(select(School).order_by(School.name)).all()
    member_counts = dict(
        db.execute(
            select(SchoolMember.school_id, func.count()).group_by(SchoolMember.school_id)
        ).all()
    )
    lesson_counts = dict(
        db.execute(select(Lesson.school_id, func.count()).group_by(Lesson.school_id)).all()
    )
    return [
        {
            **serializers.school_out(s),
            "members": int(member_counts.get(s.id, 0)),
            "lessons": int(lesson_counts.get(s.id, 0)),
        }
        for s in rows
    ]


@router.post("/schools", status_code=status.HTTP_201_CREATED)
def create_school(payload: dict, request: Request, principal: PlatformAdmin, db: DbSession) -> dict:
    name = str(payload.get("name") or "").strip()
    if len(name) < 2:
        raise NotFound("A school name is required")
    school = School(
        name=name,
        slug=f"{name.lower().replace(' ', '-')[:40]}-{invite_code(4).lower()}",
        country=str(payload.get("country") or "Nigeria"),
        default_language=str(payload.get("default_language") or "en"),
    )
    db.add(school)
    db.flush()
    audit.record(
        db,
        action="platform.school_created",
        school_id=school.id,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="school",
        entity_id=str(school.id),
        request=request,
    )
    return serializers.school_out(school)


@router.get("/users")
def list_users(
    principal: PlatformAdmin,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[dict]:
    query = select(User).order_by(User.created_at.desc())
    if search:
        query = query.where(User.email.ilike(f"%{search}%") | User.full_name.ilike(f"%{search}%"))
    rows = db.scalars(query.limit(limit)).all()
    memberships = db.execute(
        select(SchoolMember.user_id, SchoolMember.school_id, SchoolMember.role).where(
            SchoolMember.user_id.in_([u.id for u in rows])
        )
    ).all() if rows else []
    by_user: dict[uuid.UUID, list[dict]] = {}
    for user_id, school_id, role in memberships:
        by_user.setdefault(user_id, []).append({"school_id": str(school_id), "role": role})
    return [{**serializers.user_out(u), "memberships": by_user.get(u.id, [])} for u in rows]


@router.get("/audit")
def audit_log(
    principal: PlatformAdmin,
    db: DbSession,
    school_id: Annotated[uuid.UUID | None, Query()] = None,
    action: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[dict]:
    query = select(AuditLog).order_by(AuditLog.created_at.desc())
    if school_id:
        query = query.where(AuditLog.school_id == school_id)
    if action:
        query = query.where(AuditLog.action == action)
    rows = db.scalars(query.limit(limit)).all()
    return [
        {
            "id": str(a.id),
            "action": a.action,
            "school_id": str(a.school_id) if a.school_id else None,
            "actor_email": a.actor_email,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "metadata": a.metadata_,
            "ip_address": a.ip_address,
            "created_at": serializers.iso(a.created_at),
        }
        for a in rows
    ]


@router.get("/jobs")
def all_jobs(
    principal: PlatformAdmin,
    db: DbSession,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[dict]:
    query = select(AiJob).order_by(AiJob.created_at.desc())
    if status_filter:
        query = query.where(AiJob.status == status_filter)
    return [serializers.ai_job_out(j) for j in db.scalars(query.limit(limit)).all()]


@router.post("/providers/{key}/toggle")
def toggle_provider(key: str, payload: ProviderToggle, principal: PlatformAdmin, db: DbSession) -> dict:
    record = db.scalar(select(AiProvider).where(AiProvider.key == key))
    if record is None:
        record = AiProvider(key=key, display_name=key.title(), capabilities=[], is_configured=True)
        db.add(record)
    record.is_enabled = payload.enabled
    db.flush()
    return {"key": key, "enabled": record.is_enabled}


@router.get("/health")
def system_health(principal: PlatformAdmin) -> dict:
    from app.ai.speech import tts_available
    from app.services.storage import get_storage

    db_ok = healthcheck()
    redis_ok = None
    try:
        import redis

        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2)
        redis_ok = bool(client.ping())
    except Exception:  # noqa: BLE001
        redis_ok = False

    storage_ok = None
    try:
        storage = get_storage()
        storage_ok = storage.exists("__athena_probe__") or True
    except Exception:  # noqa: BLE001
        storage_ok = False

    return {
        "database": "ok" if db_ok else "down",
        "redis": "ok" if redis_ok else ("not_configured" if redis_ok is None else "down"),
        "storage": "ok" if storage_ok else "down",
        "tts_provider": "configured" if tts_available() else "not_configured",
        "ai_mode": settings.ai_mode,
        "environment": settings.environment,
        "rls_enabled": settings.rls_enabled,
    }

