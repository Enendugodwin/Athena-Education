"""Learning sessions, offline lesson bundles and signed asset delivery."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.deps import CurrentPrincipal, DbSession, StudentOnly
from app.core.errors import NotFound
from app.models.base import LessonStatus, UserRole
from app.models.identity import Student
from app.models.learning import LearningSession
from app.models.lesson import Lesson, LessonAsset
from app.models.language import Language
from app.schemas.content import LearningSessionStart, LearningSessionUpdate
from app.services import serializers
from app.services.storage import get_storage, verify_signed_key

router = APIRouter(tags=["learning"])


def _student(db, principal) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
    if student is None:
        raise NotFound("No learner record is linked to this account")
    return student


@router.post("/learning-sessions", status_code=status.HTTP_201_CREATED)
def start_session(
    payload: LearningSessionStart,
    principal: StudentOnly,
    db: DbSession,
) -> dict:
    student = _student(db, principal)
    session = LearningSession(
        school_id=student.school_id,
        student_id=student.id,
        lesson_id=payload.lesson_id,
        lesson_version_id=payload.lesson_version_id,
        language_code=payload.language_code,
        mode=payload.mode,
        accessibility_snapshot=payload.accessibility_snapshot,
        offline=payload.offline,
        blocks_viewed=[],
        events=[],
    )
    db.add(session)
    db.flush()
    return {"id": str(session.id), "started_at": serializers.iso(session.started_at)}


@router.patch("/learning-sessions/{session_id}")
def update_session(
    session_id: uuid.UUID,
    payload: LearningSessionUpdate,
    principal: StudentOnly,
    db: DbSession,
) -> dict:
    session = db.get(LearningSession, session_id)
    if session is None:
        raise NotFound("Session not found")
    student = _student(db, principal)
    if session.student_id != student.id:
        raise NotFound("Session not found")
    session.seconds_active = payload.seconds_active
    session.blocks_viewed = payload.blocks_viewed
    session.events = (session.events or [])[-400:] + payload.events
    if payload.events:
        from app.core.security import utcnow

        session.ended_at = utcnow()
    db.flush()
    return {"id": str(session.id), "seconds_active": session.seconds_active}


@router.get("/me/sessions")
def my_sessions(
    principal: StudentOnly,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[dict]:
    student = _student(db, principal)
    rows = db.scalars(
        select(LearningSession)
        .where(LearningSession.student_id == student.id)
        .order_by(LearningSession.started_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(s.id),
            "lesson_id": str(s.lesson_id) if s.lesson_id else None,
            "mode": s.mode,
            "language_code": s.language_code,
            "seconds_active": s.seconds_active,
            "started_at": serializers.iso(s.started_at),
            "ended_at": serializers.iso(s.ended_at),
            "offline": s.offline,
        }
        for s in rows
    ]


@router.get("/lessons/{lesson_id}/offline-bundle")
def offline_bundle(
    lesson_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DbSession,
    language: Annotated[str | None, Query(max_length=16)] = None,
) -> dict:
    """Everything a learner needs to study this lesson with no connection.

    The client stores this in IndexedDB and marks progress locally; nothing is
    reported as synced until the server acknowledges it.
    """
    lesson = db.get(Lesson, lesson_id)
    if lesson is None or lesson.school_id != principal.school_id_required:
        raise NotFound("Lesson not found")
    if principal.role == UserRole.STUDENT.value and lesson.status != LessonStatus.PUBLISHED.value:
        raise NotFound("Lesson not found")

    from app.api.v1.lessons import lesson_content

    content = lesson_content(lesson_id, principal, db, language)

    assessments = []
    for entry in content.get("assessments", []):
        assessment = db.get(
            __import__("app.models.learning", fromlist=["Assessment"]).Assessment, uuid.UUID(entry["id"])
        )
        if assessment is None:
            continue
        from app.services import assessments as assessment_service

        items = assessment_service.items_for(db, assessment.id)
        assessments.append(
            serializers.assessment_out(assessment, items=items, include_answers=False)
        )

    language_row = db.get(Language, content["language"])
    return {
        "bundle_version": 1,
        "generated_at": serializers.iso(None) or "",
        "lesson": content,
        "assessments": assessments,
        "language": {
            "code": content["language"],
            "direction": language_row.direction if language_row else "ltr",
        },
        "offline": {
            "store_as": "athena.lessons",
            "key": str(lesson.id),
            "note": "Progress and submissions are queued locally and synced when online.",
        },
    }


# --------------------------------------------------------------------- assets
asset_router = APIRouter(tags=["assets"])


@asset_router.get("/assets/{token}")
def get_asset(token: str) -> StreamingResponse:
    key = verify_signed_key(token)
    storage = get_storage()
    if not storage.exists(key):
        raise NotFound("Asset not found")
    data = storage.read(key)
    if key.endswith(".svg"):
        media_type = "image/svg+xml"
    elif key.endswith(".vtt"):
        media_type = "text/vtt"
    elif key.endswith(".mp3"):
        media_type = "audio/mpeg"
    elif key.endswith(".json"):
        media_type = "application/json"
    elif key.endswith(".pdf"):
        media_type = "application/pdf"
    elif key.endswith(".png"):
        media_type = "image/png"
    elif key.endswith((".jpg", ".jpeg")):
        media_type = "image/jpeg"
    else:
        media_type = "application/octet-stream"
    return StreamingResponse(
        iter([data]),
        media_type=media_type,
        headers={
            "Cache-Control": "private, max-age=600",
            "Content-Disposition": f'inline; filename="{key.split("/")[-1]}"',
            "X-Content-Type-Options": "nosniff",
        },
    )

