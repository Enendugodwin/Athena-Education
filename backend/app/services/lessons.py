"""Canonical lesson lifecycle: create, version, translate, review, publish."""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.embeddings import get_embedding_provider
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.security import utcnow
from app.models.base import AssetKind, BlockType, LessonStatus, VariantStatus
from app.models.identity import ClassEnrollment, SchoolClass, Student
from app.models.lesson import (
    ContentBlock,
    Lesson,
    LessonAsset,
    LessonAssignment,
    LessonChunk,
    LessonTranslation,
    LessonVersion,
)

ALLOWED_BLOCK_TYPES = {b.value for b in BlockType}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:48] or "block"


def block_key(block_type: str, ordinal: int, heading: str | None) -> str:
    base = _slug(heading) if heading else block_type
    return f"{ordinal:02d}_{base}"[:64]


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def next_version_number(db: Session, lesson_id: uuid.UUID) -> int:
    current = db.scalar(select(func.max(LessonVersion.version)).where(LessonVersion.lesson_id == lesson_id))
    return int(current or 0) + 1


def add_version(
    db: Session,
    *,
    lesson: Lesson,
    data: dict[str, Any],
    created_by: uuid.UUID,
    change_note: str | None = None,
    derived_from_version_id: uuid.UUID | None = None,
) -> LessonVersion:
    """Persist a new immutable version (and its blocks) from structured data."""
    version = LessonVersion(
        school_id=lesson.school_id,
        lesson_id=lesson.id,
        version=next_version_number(db, lesson.id),
        title=(data.get("title") or lesson.title)[:300],
        objectives=data.get("objectives") or [],
        duration_minutes=int(data.get("duration_minutes") or 40),
        difficulty=data.get("difficulty") or "standard",
        summary=(data.get("summary") or None),
        source_refs=data.get("source_refs") or [],
        accessibility_meta=data.get("accessibility_meta") or {},
        status=LessonStatus.DRAFT.value,
        created_by=created_by,
        change_note=change_note,
        derived_from_version_id=derived_from_version_id,
    )
    db.add(version)
    db.flush()

    for ordinal, raw in enumerate(data.get("blocks") or [], start=1):
        block_type = str(raw.get("block_type") or "explanation").lower()
        if block_type not in ALLOWED_BLOCK_TYPES:
            block_type = BlockType.EXPLANATION.value
        heading = (raw.get("heading") or None)
        body = raw.get("body") or ""
        db.add(
            ContentBlock(
                school_id=lesson.school_id,
                lesson_version_id=version.id,
                block_key=block_key(block_type, ordinal, heading),
                ordinal=ordinal,
                block_type=block_type,
                heading=heading,
                body=body,
                structured=raw.get("structured") or {},
                accessibility=raw.get("accessibility") or {},
                word_count=word_count(body),
            )
        )
    db.flush()
    lesson.current_version_id = version.id
    db.flush()
    return version


def create_lesson(
    db: Session,
    *,
    school_id: uuid.UUID,
    created_by: uuid.UUID,
    subject: str,
    topic: str,
    grade_level: str,
    source_language: str = "en",
    curriculum: str | None = None,
    origin: str = "ai_generated",
    generation_meta: dict | None = None,
    tags: list[str] | None = None,
    data: dict[str, Any] | None = None,
) -> Lesson:
    lesson = Lesson(
        school_id=school_id,
        title=(data or {}).get("title") or f"{topic}",
        subject=subject,
        topic=topic,
        grade_level=grade_level,
        curriculum=curriculum,
        source_language=source_language,
        status=LessonStatus.DRAFT.value,
        created_by=created_by,
        origin=origin,
        generation_meta=generation_meta or {},
        tags=tags or [],
    )
    db.add(lesson)
    db.flush()
    if data:
        add_version(db, lesson=lesson, data=data, created_by=created_by, change_note="Initial draft")
    return lesson


def blocks_for_version(db: Session, version_id: uuid.UUID) -> list[ContentBlock]:
    return list(
        db.scalars(
            select(ContentBlock)
            .where(ContentBlock.lesson_version_id == version_id)
            .order_by(ContentBlock.ordinal)
        ).all()
    )


def version_payload(db: Session, version: LessonVersion) -> dict[str, Any]:
    blocks = blocks_for_version(db, version.id)
    return {
        "title": version.title,
        "summary": version.summary,
        "objectives": version.objectives,
        "duration_minutes": version.duration_minutes,
        "difficulty": version.difficulty,
        "blocks": [
            {
                "block_key": b.block_key,
                "block_type": b.block_type,
                "heading": b.heading,
                "body": b.body,
                "structured": b.structured,
                "accessibility": b.accessibility,
                "ordinal": b.ordinal,
            }
            for b in blocks
        ],
    }


def index_lesson(db: Session, version: LessonVersion, *, language_code: str | None = None) -> int:
    """Chunk + embed a version so the tutor can retrieve it."""
    lesson = db.get(Lesson, version.lesson_id)
    if lesson is None:
        raise NotFound("Lesson not found")
    language = language_code or lesson.source_language

    db.query(LessonChunk).filter(
        LessonChunk.lesson_version_id == version.id,
        LessonChunk.language_code == language,
    ).delete(synchronize_session=False)

    blocks = blocks_for_version(db, version.id)
    texts: list[str] = []
    metas: list[dict] = []
    if version.summary:
        texts.append(f"{version.title}. {version.summary}")
        metas.append({"block_key": "summary", "ordinal": 0, "heading": "Summary"})
    if version.objectives:
        joined = "; ".join(str(o) for o in version.objectives)
        texts.append(f"Learning objectives for {version.title}: {joined}")
        metas.append({"block_key": "objectives", "ordinal": 0, "heading": "Objectives"})

    for block in blocks:
        body = (block.body or "").strip()
        if len(body) < 40:
            continue
        prefix = f"{block.heading}. " if block.heading else ""
        texts.append(f"{prefix}{body}")
        metas.append(
            {"block_key": block.block_key, "ordinal": block.ordinal, "heading": block.heading}
        )

    if not texts:
        return 0

    provider = get_embedding_provider()
    vectors = provider.embed(texts)
    for text, meta, vector in zip(texts, metas, vectors, strict=False):
        db.add(
            LessonChunk(
                school_id=lesson.school_id,
                lesson_id=lesson.id,
                lesson_version_id=version.id,
                language_code=language,
                block_key=meta["block_key"],
                ordinal=meta["ordinal"],
                text=text,
                tokens=len(text) // 4,
                embedding=vector,
                embedding_model=provider.name,
                metadata_={"heading": meta["heading"]},
            )
        )
    db.flush()
    return len(texts)


def approve(db: Session, *, lesson: Lesson, version: LessonVersion, approver_id: uuid.UUID) -> None:
    if version.status == LessonStatus.PUBLISHED.value:
        raise Conflict("This version is already published")
    version.status = LessonStatus.APPROVED.value
    version.approved_by = approver_id
    version.approved_at = utcnow().isoformat()
    if lesson.status in {LessonStatus.DRAFT.value, LessonStatus.IN_REVIEW.value}:
        lesson.status = LessonStatus.APPROVED.value
    db.flush()


def publish(db: Session, *, lesson: Lesson, version: LessonVersion, publisher_id: uuid.UUID) -> LessonVersion:
    if version.status not in {LessonStatus.APPROVED.value, LessonStatus.PUBLISHED.value}:
        raise Conflict("A lesson must be approved before it is published")
    blocks = blocks_for_version(db, version.id)
    if not blocks:
        raise ValidationFailed("A lesson cannot be published without content blocks")
    if not any(b.block_type == BlockType.EXPLANATION.value for b in blocks):
        raise ValidationFailed("A lesson needs at least one explanation block before publishing")
    version.status = LessonStatus.PUBLISHED.value
    lesson.status = LessonStatus.PUBLISHED.value
    lesson.published_at = utcnow().isoformat()
    lesson.current_version_id = version.id
    index_lesson(db, version)
    db.flush()
    return version


def editable_version(db: Session, lesson: Lesson) -> LessonVersion:
    if lesson.current_version_id is None:
        raise Conflict("Lesson has no version yet")
    version = db.get(LessonVersion, lesson.current_version_id)
    if version is None:
        raise NotFound("Lesson version not found")
    return version


def assign(
    db: Session,
    *,
    lesson: Lesson,
    assigned_by: uuid.UUID,
    class_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    due_date: str | None = None,
) -> LessonAssignment:
    if lesson.status != LessonStatus.PUBLISHED.value:
        raise Conflict("Only published lessons can be assigned")
    if class_id is None and student_id is None:
        raise ValidationFailed("Assign to a class or to a student")

    if class_id:
        klass = db.get(SchoolClass, class_id)
        if klass is None or klass.school_id != lesson.school_id:
            raise NotFound("Class not found")
    if student_id:
        student = db.get(Student, student_id)
        if student is None or student.school_id != lesson.school_id:
            raise NotFound("Student not found")

    existing = db.scalar(
        select(LessonAssignment).where(
            LessonAssignment.lesson_id == lesson.id,
            LessonAssignment.class_id == class_id if class_id else LessonAssignment.class_id.is_(None),
            LessonAssignment.student_id == student_id if student_id else LessonAssignment.student_id.is_(None),
        )
    )
    if existing:
        existing.is_active = True
        existing.due_date = due_date or existing.due_date
        db.flush()
        return existing

    assignment = LessonAssignment(
        school_id=lesson.school_id,
        lesson_id=lesson.id,
        class_id=class_id,
        student_id=student_id,
        assigned_by=assigned_by,
        due_date=due_date,
    )
    db.add(assignment)
    db.flush()
    return assignment


def lessons_for_student(db: Session, student: Student) -> list[Lesson]:
    class_ids = [
        row[0]
        for row in db.execute(
            select(ClassEnrollment.class_id).where(
                ClassEnrollment.student_id == student.id, ClassEnrollment.status == "active"
            )
        ).all()
    ]
    published = select(Lesson).where(
        Lesson.school_id == student.school_id, Lesson.status == LessonStatus.PUBLISHED.value
    )
    assigned_ids = select(LessonAssignment.lesson_id).where(
        LessonAssignment.is_active.is_(True),
        (LessonAssignment.student_id == student.id)
        | (LessonAssignment.class_id.in_(class_ids) if class_ids else False),
    )
    return list(db.scalars(published.where(Lesson.id.in_(assigned_ids)).order_by(Lesson.created_at.desc())).all())


def best_variant(
    db: Session, lesson: Lesson, language_code: str
) -> tuple[LessonVersion | None, LessonTranslation | None]:
    """Return (version, translation) appropriate for a learner's language.

    Only approved/published translations are served. Otherwise the canonical
    version in the source language is used and the caller is told so.
    """
    if lesson.current_version_id is None:
        return None, None
    version = db.get(LessonVersion, lesson.current_version_id)
    if version is None:
        return None, None
    if language_code == lesson.source_language:
        return version, None
    translation = db.scalar(
        select(LessonTranslation).where(
            LessonTranslation.lesson_version_id == version.id,
            LessonTranslation.language_code == language_code,
            LessonTranslation.status.in_([VariantStatus.APPROVED.value, VariantStatus.PUBLISHED.value]),
        )
    )
    return version, translation


def assert_owner(lesson: Lesson, school_id: uuid.UUID) -> None:
    if lesson.school_id != school_id:
        # RLS already blocks this, but never rely on a single control.
        raise Forbidden("This lesson belongs to another school")


def assets_for_lesson(db: Session, lesson_id: uuid.UUID, kind: str | None = None) -> list[LessonAsset]:
    query = select(LessonAsset).where(LessonAsset.lesson_id == lesson_id)
    if kind:
        query = query.where(LessonAsset.kind == kind)
    return list(db.scalars(query.order_by(LessonAsset.created_at)).all())
