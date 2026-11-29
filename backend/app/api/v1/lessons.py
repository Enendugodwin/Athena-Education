"""Lesson studio, uploads, versions, publishing, translation and accessibility assets."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Query, Request, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentPrincipal, DbSession, TeacherOrAdmin
from app.core.errors import AppError, Forbidden, NotFound, ValidationFailed
from app.models.base import LessonStatus, UserRole, VariantStatus
from app.models.identity import ClassEnrollment, Student
from app.models.learning import Assessment, MasteryRecord
from app.models.lesson import (
    Lesson,
    LessonAsset,
    LessonTranslation,
    LessonVersion,
)
from app.schemas.content import (
    AssignRequest,
    AudioRequest,
    CaptionRequest,
    LessonCreateRequest,
    LessonGenerateRequest,
    LessonUpdateRequest,
    ReviewRequest,
    SimplifyRequest,
    TranslateRequest,
    TranslationPatch,
    VersionCreateRequest,
)
from app.services import audit, jobs, lessons, serializers, translations
from app.services.extraction import extract
from app.services.storage import ALLOWED_MIME, content_hash, get_storage, scan_for_malware

router = APIRouter(tags=["lessons"])


def _get_lesson(db: Session, lesson_id: uuid.UUID, school_id: uuid.UUID) -> Lesson:
    lesson = db.get(Lesson, lesson_id)
    if lesson is None or lesson.school_id != school_id:
        raise NotFound("Lesson not found")
    return lesson


def _version_or_current(db: Session, lesson: Lesson, version_id: uuid.UUID | None) -> LessonVersion:
    target = version_id or lesson.current_version_id
    if target is None:
        raise NotFound("This lesson has no version yet")
    version = db.get(LessonVersion, target)
    if version is None or version.lesson_id != lesson.id:
        raise NotFound("Lesson version not found")
    return version


def _student_for(db: Session, principal) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
    if student is None:
        raise NotFound("No learner record is linked to this account")
    return student


def _is_assigned(db: Session, lesson: Lesson, student: Student) -> bool:
    from app.models.lesson import LessonAssignment

    class_ids = [
        row[0]
        for row in db.execute(
            select(ClassEnrollment.class_id).where(
                ClassEnrollment.student_id == student.id, ClassEnrollment.status == "active"
            )
        ).all()
    ]
    query = select(LessonAssignment.id).where(
        LessonAssignment.lesson_id == lesson.id,
        LessonAssignment.is_active.is_(True),
        or_(
            LessonAssignment.student_id == student.id,
            LessonAssignment.class_id.in_(class_ids) if class_ids else False,
        ),
    )
    return db.scalar(query) is not None


# ------------------------------------------------------------------- listing
@router.get("/lessons")
def list_lessons(
    principal: CurrentPrincipal,
    db: DbSession,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    subject: Annotated[str | None, Query(max_length=80)] = None,
    grade_level: Annotated[str | None, Query(max_length=32)] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict]:
    school_id = principal.school_id_required

    if principal.role == UserRole.STUDENT.value:
        student = _student_for(db, principal)
        assigned = lessons.lessons_for_student(db, student)
        return [_summary(db, lesson) for lesson in assigned]

    query = select(Lesson).where(Lesson.school_id == school_id)
    if status_filter:
        query = query.where(Lesson.status == status_filter)
    if subject:
        query = query.where(Lesson.subject == subject)
    if grade_level:
        query = query.where(Lesson.grade_level == grade_level)
    if search:
        query = query.where(
            or_(Lesson.title.ilike(f"%{search}%"), Lesson.topic.ilike(f"%{search}%"))
        )
    if principal.role == UserRole.TEACHER.value:
        query = query.where(
            or_(Lesson.created_by == principal.user_id, Lesson.status == LessonStatus.PUBLISHED.value)
        )
    rows = list(db.scalars(query.order_by(Lesson.updated_at.desc()).limit(limit)).all())
    return [_summary(db, lesson) for lesson in rows]


def _summary(db: Session, lesson: Lesson) -> dict:
    version = db.get(LessonVersion, lesson.current_version_id) if lesson.current_version_id else None
    count = db.scalar(
        select(func.count())
        .select_from(LessonTranslation)
        .where(LessonTranslation.lesson_id == lesson.id)
    )
    return serializers.lesson_summary(lesson, version=version, translations=int(count or 0))


# ---------------------------------------------------------------- generation
@router.post("/lessons/generate", status_code=status.HTTP_202_ACCEPTED)
def generate_lesson(
    payload: LessonGenerateRequest,
    background: BackgroundTasks,
    request: Request,
    principal: TeacherOrAdmin,
    db: DbSession,
) -> dict:
    job = jobs.submit(
        db,
        kind="lesson_generation",
        payload={
            "subject": payload.subject,
            "topic": payload.topic,
            "grade_level": payload.grade_level,
            "objectives": payload.objectives,
            "duration_minutes": payload.duration_minutes,
            "curriculum": payload.curriculum,
            "difficulty": payload.difficulty,
            "language": payload.language,
            "auto_translate": payload.auto_translate,
        },
        school_id=principal.school_id_required,
        user_id=principal.user_id,
        entity_type="lesson",
        dispatch_now=False,
    )
    jobs.enqueue(background, job)
    audit.record(
        db,
        action="lesson.generation_requested",
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="ai_job",
        entity_id=str(job.id),
        metadata={"topic": payload.topic, "language": payload.language},
        request=request,
    )
    return {"job_id": str(job.id), "status": job.status}


@router.post("/lessons", status_code=status.HTTP_201_CREATED)
def create_lesson(payload: LessonCreateRequest, principal: TeacherOrAdmin, db: DbSession) -> dict:
    lesson = lessons.create_lesson(
        db,
        school_id=principal.school_id_required,
        created_by=principal.user_id,
        subject=payload.subject,
        topic=payload.topic,
        grade_level=payload.grade_level,
        source_language=payload.source_language,
        curriculum=payload.curriculum,
        origin="manual",
        data={
            "title": payload.title,
            "summary": payload.summary,
            "objectives": payload.objectives,
            "duration_minutes": payload.duration_minutes,
            "difficulty": payload.difficulty,
            "blocks": [b.model_dump() for b in payload.blocks],
        }
        if payload.blocks
        else None,
    )
    return _summary(db, lesson)


@router.get("/lessons/{lesson_id}")
def get_lesson(lesson_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    version = _version_or_current(db, lesson, None) if lesson.current_version_id else None
    data = _summary(db, lesson)
    data["versions"] = [
        serializers.version_out(v)
        for v in db.scalars(
            select(LessonVersion)
            .where(LessonVersion.lesson_id == lesson.id)
            .order_by(LessonVersion.version.desc())
        ).all()
    ]
    if version:
        data["current_version"] = serializers.version_out(
            version, lessons.blocks_for_version(db, version.id)
        )
    data["translations"] = [
        serializers.translation_out(t)
        for t in db.scalars(
            select(LessonTranslation)
            .where(LessonTranslation.lesson_id == lesson.id)
            .order_by(LessonTranslation.language_code)
        ).all()
    ]
    data["assets"] = [
        serializers.asset_out(a)
        for a in db.scalars(
            select(LessonAsset).where(LessonAsset.lesson_id == lesson.id).order_by(LessonAsset.created_at)
        ).all()
    ]
    data["assessments"] = [
        {"id": str(a.id), "title": a.title, "status": a.status, "difficulty": a.difficulty}
        for a in db.scalars(select(Assessment).where(Assessment.lesson_id == lesson.id)).all()
    ]
    return data


@router.patch("/lessons/{lesson_id}")
def update_lesson(lesson_id: uuid.UUID, payload: LessonUpdateRequest, principal: TeacherOrAdmin, db: DbSession) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(lesson, field, value)
    db.flush()
    return _summary(db, lesson)


@router.post("/lessons/{lesson_id}/versions", status_code=status.HTTP_201_CREATED)
def create_version(lesson_id: uuid.UUID, payload: VersionCreateRequest, principal: TeacherOrAdmin, db: DbSession) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    version = lessons.add_version(
        db,
        lesson=lesson,
        data=payload.model_dump(),
        created_by=principal.user_id,
        change_note=payload.change_note or "Teacher edited the lesson",
        derived_from_version_id=lesson.current_version_id,
    )
    return serializers.version_out(version, lessons.blocks_for_version(db, version.id))


@router.get("/lessons/{lesson_id}/versions")
def list_versions(lesson_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> list[dict]:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    rows = db.scalars(
        select(LessonVersion).where(LessonVersion.lesson_id == lesson.id).order_by(LessonVersion.version.desc())
    ).all()
    return [serializers.version_out(v) for v in rows]


@router.post("/lessons/{lesson_id}/approve")
def approve_lesson(
    lesson_id: uuid.UUID,
    principal: TeacherOrAdmin,
    db: DbSession,
    version_id: Annotated[uuid.UUID | None, Query()] = None,
) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    version = _version_or_current(db, lesson, version_id)
    lessons.approve(db, lesson=lesson, version=version, approver_id=principal.user_id)
    return {"lesson_id": str(lesson.id), "version_id": str(version.id), "status": version.status}


@router.post("/lessons/{lesson_id}/publish")
def publish_lesson(
    lesson_id: uuid.UUID,
    request: Request,
    principal: TeacherOrAdmin,
    db: DbSession,
    version_id: Annotated[uuid.UUID | None, Query()] = None,
) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    version = _version_or_current(db, lesson, version_id)
    if principal.user_id != lesson.created_by and principal.role != UserRole.SCHOOL_ADMIN.value:
        raise Forbidden("Only the author or a school administrator can publish this lesson")
    lessons.publish(db, lesson=lesson, version=version, publisher_id=principal.user_id)
    audit.record(
        db,
        action="lesson.published",
        school_id=lesson.school_id,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="lesson",
        entity_id=str(lesson.id),
        metadata={"version": version.version},
        request=request,
    )
    return {"lesson_id": str(lesson.id), "status": lesson.status, "version": version.version}


@router.post("/lessons/{lesson_id}/assign", status_code=status.HTTP_201_CREATED)
def assign_lesson(lesson_id: uuid.UUID, payload: AssignRequest, principal: TeacherOrAdmin, db: DbSession) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    assignment = lessons.assign(
        db,
        lesson=lesson,
        assigned_by=principal.user_id,
        class_id=payload.class_id,
        student_id=payload.student_id,
        due_date=payload.due_date,
    )
    return serializers.assignment_out(assignment)


# ------------------------------------------------------------- learner content
@router.get("/lessons/{lesson_id}/content")
def lesson_content(
    lesson_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DbSession,
    language: Annotated[str | None, Query(max_length=16)] = None,
) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    if principal.role == UserRole.STUDENT.value:
        student = _student_for(db, principal)
        if lesson.status != LessonStatus.PUBLISHED.value or not _is_assigned(db, lesson, student):
            raise Forbidden("This lesson has not been assigned to you")

    version = _version_or_current(db, lesson, None)
    target_language = language or principal.user.preferred_language or lesson.source_language
    resolved_version, translation = lessons.best_variant(db, lesson, target_language)

    payload = {
        "lesson_id": str(lesson.id),
        "version_id": str(version.id),
        "version": version.version,
        "title": version.title,
        "subject": lesson.subject,
        "topic": lesson.topic,
        "grade_level": lesson.grade_level,
        "source_language": lesson.source_language,
        "language": target_language,
        "requested_language": target_language,
        "language_available": translation is not None or target_language == lesson.source_language,
        "fallback_used": translation is None and target_language != lesson.source_language,
        "objectives": version.objectives,
        "summary": version.summary,
        "duration_minutes": version.duration_minutes,
        "difficulty": version.difficulty,
        "blocks": [],
        "assets": [],
        "assessments": [],
        "translation_status": translation.status if translation else None,
        "translation_quality": translation.quality_score if translation else None,
    }

    if translation:
        payload["title"] = translation.title
        payload["summary"] = translation.summary
        payload["objectives"] = translation.objectives
        payload["blocks"] = [
            {
                "block_key": b.get("block_key"),
                "block_type": b.get("block_type"),
                "heading": b.get("heading"),
                "body": b.get("body"),
                "structured": b.get("structured") or {},
                "accessibility": b.get("accessibility") or {},
                "ordinal": b.get("ordinal"),
            }
            for b in translation.blocks or []
        ]
    else:
        payload["blocks"] = [
            serializers.block_out(b) for b in lessons.blocks_for_version(db, version.id)
        ]

    payload["assets"] = [
        serializers.asset_out(a)
        for a in db.scalars(
            select(LessonAsset).where(
                LessonAsset.lesson_id == lesson.id,
                LessonAsset.language_code.in_([target_language, lesson.source_language]),
            )
        ).all()
    ]
    assessment_query = select(Assessment).where(Assessment.lesson_id == lesson.id)
    if principal.role == UserRole.STUDENT.value:
        assessment_query = assessment_query.where(Assessment.status == "published")
    payload["assessments"] = [
        {
            "id": str(a.id),
            "title": a.title,
            "language_code": a.language_code,
            "difficulty": a.difficulty,
            "duration_minutes": a.duration_minutes,
        }
        for a in db.scalars(assessment_query).all()
    ]
    return payload


# ---------------------------------------------------------------- translation
@router.post("/lessons/{lesson_id}/translations", status_code=status.HTTP_202_ACCEPTED)
def request_translation(
    lesson_id: uuid.UUID,
    payload: TranslateRequest,
    background: BackgroundTasks,
    principal: TeacherOrAdmin,
    db: DbSession,
) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    version = _version_or_current(db, lesson, None)

    # Fail fast: an unknown language must never become a failed background job.
    from app.models.language import Language

    for code in payload.languages:
        if db.get(Language, code) is None:
            raise NotFound(f"Language '{code}' is not in the registry")
    if lesson.source_language in payload.languages and len(payload.languages) == 1:
        raise ValidationFailed("The lesson already exists in that language")

    job = jobs.submit(
        db,
        kind="translation",
        payload={
            "lesson_id": str(lesson.id),
            "lesson_version_id": str(version.id),
            "languages": payload.languages,
            "force": payload.force,
        },
        school_id=lesson.school_id,
        user_id=principal.user_id,
        entity_type="lesson",
        entity_id=str(lesson.id),
        dispatch_now=False,
    )
    jobs.enqueue(background, job)
    return {"job_id": str(job.id), "status": job.status, "languages": payload.languages}


@router.get("/lessons/{lesson_id}/translations")
def list_translations(lesson_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> list[dict]:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    rows = db.scalars(
        select(LessonTranslation)
        .where(LessonTranslation.lesson_id == lesson.id)
        .order_by(LessonTranslation.language_code)
    ).all()
    return [serializers.translation_out(t) for t in rows]


@router.get("/translations/review-queue")
def translation_review_queue(
    principal: CurrentPrincipal,
    db: DbSession,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
) -> list[dict]:
    """Every translation awaiting review, across lessons."""
    query = (
        select(LessonTranslation)
        .where(LessonTranslation.school_id == principal.school_id_required)
        .order_by(LessonTranslation.created_at.desc())
        .limit(limit)
    )
    if status_filter:
        query = query.where(LessonTranslation.status == status_filter)
    else:
        query = query.where(
            LessonTranslation.status.in_(
                [
                    VariantStatus.NEEDS_REVIEW.value,
                    VariantStatus.MACHINE_TRANSLATED.value,
                    VariantStatus.DRAFT.value,
                ]
            )
        )
    rows = db.scalars(query).all()
    lessons = {
        lesson.id: lesson
        for lesson in db.scalars(
            select(Lesson).where(Lesson.id.in_([r.lesson_id for r in rows]))
        ).all()
    } if rows else {}
    return [
        {
            **serializers.translation_out(row),
            "lesson_title": lessons[row.lesson_id].title if row.lesson_id in lessons else None,
            "subject": lessons[row.lesson_id].subject if row.lesson_id in lessons else None,
        }
        for row in rows
    ]


@router.get("/translations/{translation_id}")
def get_translation(translation_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    translation = db.get(LessonTranslation, translation_id)
    if translation is None or translation.school_id != principal.school_id_required:
        raise NotFound("Translation not found")
    return serializers.translation_out(translation)


@router.patch("/translations/{translation_id}")
def edit_translation(translation_id: uuid.UUID, payload: TranslationPatch, principal: TeacherOrAdmin, db: DbSession) -> dict:
    translation = db.get(LessonTranslation, translation_id)
    if translation is None or translation.school_id != principal.school_id_required:
        raise NotFound("Translation not found")
    translations.apply_correction(
        db, translation=translation, payload=payload.model_dump(exclude_unset=True), actor_id=principal.user_id
    )
    return serializers.translation_out(translation)


@router.post("/translations/{translation_id}/review")
def review_translation(
    translation_id: uuid.UUID,
    payload: ReviewRequest,
    request: Request,
    principal: TeacherOrAdmin,
    db: DbSession,
) -> dict:
    translation = db.get(LessonTranslation, translation_id)
    if translation is None or translation.school_id != principal.school_id_required:
        raise NotFound("Translation not found")
    translations.review_translation(
        db,
        translation=translation,
        reviewer_id=principal.user_id,
        decision=payload.decision,
        notes=payload.notes,
        checklist=payload.checklist,
    )
    audit.record(
        db,
        action="translation.reviewed",
        school_id=translation.school_id,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="lesson_translation",
        entity_id=str(translation.id),
        metadata={"decision": payload.decision, "language": translation.language_code},
        request=request,
    )
    return serializers.translation_out(translation)


# --------------------------------------------------------------- accessibility
@router.post("/lessons/{lesson_id}/audio", status_code=status.HTTP_202_ACCEPTED)
def request_audio(
    lesson_id: uuid.UUID,
    payload: AudioRequest,
    background: BackgroundTasks,
    principal: CurrentPrincipal,
    db: DbSession,
) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    job = jobs.submit(
        db,
        kind="audio_generation",
        payload={
            "lesson_id": str(lesson.id),
            "language": payload.language,
            "block_keys": payload.block_keys,
            "voice": payload.voice,
        },
        school_id=lesson.school_id,
        user_id=principal.user_id,
        entity_type="lesson",
        entity_id=str(lesson.id),
        dispatch_now=False,
    )
    jobs.enqueue(background, job)
    return {"job_id": str(job.id), "status": job.status}


@router.post("/lessons/{lesson_id}/captions", status_code=status.HTTP_202_ACCEPTED)
def request_captions(
    lesson_id: uuid.UUID,
    payload: CaptionRequest,
    background: BackgroundTasks,
    principal: CurrentPrincipal,
    db: DbSession,
) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    job = jobs.submit(
        db,
        kind="transcript_generation",
        payload={"lesson_id": str(lesson.id), "language": payload.language},
        school_id=lesson.school_id,
        user_id=principal.user_id,
        entity_type="lesson",
        entity_id=str(lesson.id),
        dispatch_now=False,
    )
    jobs.enqueue(background, job)
    return {"job_id": str(job.id), "status": job.status}


@router.get("/lessons/{lesson_id}/assets")
def list_assets(
    lesson_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DbSession,
    kind: Annotated[str | None, Query(max_length=32)] = None,
) -> list[dict]:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    assets = lessons.assets_for_lesson(db, lesson.id, kind)
    return [serializers.asset_out(a) for a in assets]


# ------------------------------------------------------------------- upload
@router.post("/uploads", status_code=status.HTTP_201_CREATED)
def upload_lesson(
    background: BackgroundTasks,
    request: Request,
    principal: TeacherOrAdmin,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    subject: Annotated[str, Form(min_length=2, max_length=80)] = "General",
    topic: Annotated[str, Form(min_length=2, max_length=200)] = "Uploaded lesson",
    grade_level: Annotated[str, Form(min_length=1, max_length=32)] = "6",
    language: Annotated[str, Form(max_length=16)] = "en",
    create_lesson: Annotated[bool, Form()] = True,
) -> dict:
    if not file.filename:
        raise ValidationFailed("A file is required")
    content_type = file.content_type or "application/octet-stream"
    if content_type not in ALLOWED_MIME:
        raise ValidationFailed(f"Unsupported file type: {content_type}")

    data = file.file.read(settings.upload_max_bytes + 1)
    if len(data) > settings.upload_max_bytes:
        raise AppError(
            f"File is larger than the {settings.upload_max_bytes // (1024 * 1024)} MB limit",
            code="file_too_large",
            status_code=413,
        )
    if not data:
        raise ValidationFailed("The uploaded file is empty")

    findings = scan_for_malware(data, file.filename)
    if findings:
        audit.record(
            db,
            action="upload.blocked",
            school_id=principal.school_id_required,
            actor_id=principal.user_id,
            entity_type="upload",
            metadata={"filename": file.filename, "findings": findings},
            request=request,
        )
        raise ValidationFailed(
            "This file was rejected by the security scan", details={"findings": findings}
        )

    extracted = extract(file.filename, data, declared_type=content_type)
    storage = get_storage()
    key = storage.save(data, content_type=content_type)

    audit.record(
        db,
        action="lesson.uploaded",
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="upload",
        metadata={
            "filename": file.filename,
            "bytes": len(data),
            "sha256": content_hash(data),
            "characters_extracted": extracted.characters,
            "injection_flags": len(extracted.injection_flags),
        },
        request=request,
    )

    response = {
        "storage_key": key,
        "filename": file.filename,
        "bytes": len(data),
        "content_type": content_type,
        "page_count": extracted.page_count,
        "characters": extracted.characters,
        "detected_language": extracted.detected_language,
        "warnings": extracted.warnings,
        "injection_flags": extracted.injection_flags,
        "sections": extracted.sections[:40],
        "preview": extracted.text[:3000],
        "lesson_id": None,
        "job_id": None,
    }

    if create_lesson:
        job = jobs.submit(
            db,
            kind="document_structuring",
            payload={
                "title": extracted.title,
                "document_text": extracted.text,
                "language": language or extracted.detected_language,
                "grade_level": grade_level,
                "subject": subject,
                "topic": topic,
                "storage_key": key,
                "mime_type": content_type,
                "byte_size": len(data),
                "filename": file.filename,
                "warnings": extracted.warnings,
                "injection_flags": extracted.injection_flags,
            },
            school_id=principal.school_id_required,
            user_id=principal.user_id,
            entity_type="lesson",
            dispatch_now=False,
        )
        jobs.enqueue(background, job)
        response["job_id"] = str(job.id)

    return response


# ------------------------------------------------------------ adaptivity hook
@router.post("/lessons/{lesson_id}/simplify", status_code=status.HTTP_202_ACCEPTED)
def simplify_lesson(
    lesson_id: uuid.UUID,
    payload: SimplifyRequest,
    background: BackgroundTasks,
    principal: TeacherOrAdmin,
    db: DbSession,
) -> dict:
    lesson = _get_lesson(db, lesson_id, principal.school_id_required)
    student = db.get(Student, payload.student_id)
    if student is None or student.school_id != principal.school_id_required:
        raise NotFound("Student not found")

    record = db.scalar(
        select(MasteryRecord)
        .where(MasteryRecord.student_id == student.id, MasteryRecord.topic == lesson.topic)
        .order_by(MasteryRecord.updated_at.desc())
    )
    from app.models.learning import Intervention

    open_intervention = db.scalar(
        select(Intervention)
        .where(
            Intervention.student_id == student.id,
            Intervention.status == "open",
            Intervention.kind == "reteach_foundational",
        )
        .order_by(Intervention.created_at.desc())
    )
    job = jobs.submit(
        db,
        kind="simplified_explanation",
        payload={
            "lesson_id": str(lesson.id),
            "student_id": str(student.id),
            "intervention_id": str(open_intervention.id) if open_intervention else None,
            "score_percent": round((record.mastery_score if record else 0) * 100, 1),
            "missed_concepts": (record.history or [{}])[-1].get("missed", []) if record else [],
            "language": payload.language or lesson.source_language,
        },
        school_id=lesson.school_id,
        user_id=principal.user_id,
        entity_type="lesson",
        entity_id=str(lesson.id),
        dispatch_now=False,
    )
    jobs.enqueue(background, job)
    return {"job_id": str(job.id), "status": job.status}
