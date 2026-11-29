"""Assessments, submissions, offline sync, mastery and interventions."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select

from app.core.config import settings
from app.core.deps import CurrentPrincipal, DbSession, StudentOnly, TeacherOrAdmin
from app.core.errors import Forbidden, NotFound
from app.models.base import MasteryLevel, UserRole
from app.models.identity import Student
from app.models.learning import (
    Assessment,
    Intervention,
    MasteryRecord,
    Submission,
)
from app.schemas.content import AssessmentCreate, AssessmentReviewIn, AssessmentUpdate, SubmissionIn
from app.services import adaptive, audit, serializers
from app.services import assessments as service

router = APIRouter(tags=["assessment"])


def _student_for(db, principal) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
    if student is None:
        raise NotFound("No learner record is linked to this account")
    return student


@router.get("/assessments")
def list_assessments(
    principal: TeacherOrAdmin,
    db: DbSession,
    lesson_id: Annotated[uuid.UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict]:
    query = select(Assessment).where(Assessment.school_id == principal.school_id_required)
    if lesson_id:
        query = query.where(Assessment.lesson_id == lesson_id)
    rows = db.scalars(query.order_by(Assessment.created_at.desc()).limit(limit)).all()
    return [serializers.assessment_out(a) for a in rows]


@router.post("/assessments", status_code=status.HTTP_201_CREATED)
def create_assessment(payload: AssessmentCreate, principal: TeacherOrAdmin, db: DbSession) -> dict:
    lesson = None
    if payload.lesson_id:
        from app.models.lesson import Lesson

        lesson = db.get(Lesson, payload.lesson_id)
        if lesson is None or lesson.school_id != principal.school_id_required:
            raise NotFound("Lesson not found")

    assessment = service.create_assessment(
        db,
        school_id=principal.school_id_required,
        created_by=principal.user_id,
        title=payload.title,
        topic=payload.topic,
        subject=payload.subject,
        items=[i.model_dump() for i in payload.items],
        lesson=lesson,
        language_code=payload.language_code,
        difficulty=payload.difficulty,
        instructions=payload.instructions,
        passing_score=payload.passing_score,
        quality_weight=payload.quality_weight,
        duration_minutes=payload.duration_minutes,
    )
    return serializers.assessment_out(assessment, items=service.items_for(db, assessment.id))


def _owned_assessment(db, assessment_id: uuid.UUID, principal) -> Assessment:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None or assessment.school_id != principal.school_id_required:
        raise NotFound("Assessment not found")
    return assessment


@router.patch("/assessments/{assessment_id}")
def update_assessment(
    assessment_id: uuid.UUID, payload: AssessmentUpdate, principal: TeacherOrAdmin, db: DbSession
) -> dict:
    assessment = _owned_assessment(db, assessment_id, principal)
    if assessment.status not in {"draft", "changes_requested"}:
        raise Forbidden("Only a draft or returned assessment can be edited")
    changes = payload.model_dump(exclude_unset=True)
    items = changes.pop("items", None)
    for field, value in changes.items():
        if field == "quality_weight" and value is None:
            continue
        setattr(assessment, field, value)
    if items is not None:
        service.replace_items(db, assessment=assessment, items=[item.model_dump() for item in items])
    assessment.status = "draft"
    assessment.review_notes = None
    db.flush()
    return serializers.assessment_out(assessment, items=service.items_for(db, assessment.id))


@router.post("/assessments/{assessment_id}/submit-review")
def submit_assessment_for_review(assessment_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> dict:
    assessment = _owned_assessment(db, assessment_id, principal)
    if assessment.status not in {"draft", "changes_requested"}:
        raise Forbidden("Only a draft or returned assessment can be submitted for review")
    if not service.items_for(db, assessment.id):
        raise Forbidden("Add at least one question before review")
    assessment.status = "in_review"
    db.flush()
    return serializers.assessment_out(assessment)


@router.post("/assessments/{assessment_id}/review")
def review_assessment(
    assessment_id: uuid.UUID, payload: AssessmentReviewIn, principal: TeacherOrAdmin, db: DbSession
) -> dict:
    assessment = _owned_assessment(db, assessment_id, principal)
    if assessment.status != "in_review":
        raise Forbidden("Only an assessment in review can be reviewed")
    assessment.status = payload.decision
    assessment.review_notes = payload.notes
    assessment.reviewed_by = principal.user_id
    from app.core.security import utcnow

    assessment.reviewed_at = utcnow()
    db.flush()
    return serializers.assessment_out(assessment)


@router.post("/assessments/{assessment_id}/publish")
def publish_assessment(assessment_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> dict:
    assessment = _owned_assessment(db, assessment_id, principal)
    if assessment.status != "approved":
        raise Forbidden("A reviewed and approved assessment is required before publishing")
    assessment.status = "published"
    db.flush()
    return serializers.assessment_out(assessment)


@router.get("/assessments/{assessment_id}")
def get_assessment(assessment_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None or assessment.school_id != principal.school_id_required:
        raise NotFound("Assessment not found")
    is_student = principal.role == UserRole.STUDENT.value
    if is_student and assessment.status != "published":
        raise NotFound("Assessment not found")

    items = service.items_for(db, assessment.id)
    data = serializers.assessment_out(assessment, items=items, include_answers=not is_student)

    if is_student:
        student = _student_for(db, principal)
        existing = db.scalar(
            select(Submission)
            .where(
                Submission.assessment_id == assessment.id,
                Submission.student_id == student.id,
            )
            .order_by(Submission.created_at.desc())
        )
        data["my_submission"] = serializers.submission_out(existing) if existing else None
        data["attempt_number"] = (existing.attempt_number + 1) if existing else 1
    return data


@router.post("/assessments/{assessment_id}/submissions", status_code=status.HTTP_201_CREATED)
def submit_assessment(
    assessment_id: uuid.UUID,
    payload: SubmissionIn,
    request: Request,
    principal: StudentOnly,
    db: DbSession,
) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None or assessment.school_id != principal.school_id_required:
        raise NotFound("Assessment not found")
    if assessment.status != "published":
        raise Forbidden("This assessment is not published yet")
    student = _student_for(db, principal)

    submission, touched = service.submit(
        db,
        assessment=assessment,
        student=student,
        answers=payload.answers,
        language_code=payload.language_code,
        input_mode=payload.input_mode,
        client_submission_id=payload.client_submission_id,
        offline_created_at=payload.offline_created_at,
        accessibility_snapshot=payload.accessibility_snapshot,
    )
    audit.record(
        db,
        action="submission.created",
        school_id=assessment.school_id,
        actor_id=principal.user_id,
        entity_type="submission",
        entity_id=str(submission.id),
        metadata={"input_mode": payload.input_mode, "offline": bool(payload.offline_created_at)},
        request=request,
    )
    return {
        "submission": serializers.submission_out(submission),
        "mastery": [adaptive.mastery_dict(m) for m in touched],
        "recommendations": adaptive.recommendations_for(db, student=student),
    }


@router.post("/submissions/sync", status_code=status.HTTP_200_OK)
def sync_offline_submissions(
    items: list[SubmissionIn],
    principal: StudentOnly,
    db: DbSession,
) -> dict:
    """Idempotent batch sync for the offline queue.

    Each item carries a ``client_submission_id``; replays return the stored
    result instead of creating a duplicate.
    """
    student = _student_for(db, principal)
    accepted: list[dict] = []
    rejected: list[dict] = []

    for item in items:
        if not item.client_submission_id:
            rejected.append({"client_id": None, "reason": "client_submission_id is required"})
            continue
        assessment = db.scalar(
            select(Assessment).where(
                Assessment.school_id == principal.school_id_required,
                Assessment.id.in_(
                    select(Submission.assessment_id).where(
                        Submission.client_submission_id == item.client_submission_id
                    )
                ),
            )
        )
        if assessment is None:
            # Nothing synced yet: the client also sends the assessment id in answers metadata.
            assessment_id = (item.accessibility_snapshot or {}).get("assessment_id")
            if not assessment_id:
                rejected.append({"client_id": item.client_submission_id, "reason": "assessment_id missing"})
                continue
            assessment = db.get(Assessment, uuid.UUID(str(assessment_id)))
            if assessment is None or assessment.school_id != principal.school_id_required:
                rejected.append({"client_id": item.client_submission_id, "reason": "assessment not found"})
                continue

        submission, _ = service.submit(
            db,
            assessment=assessment,
            student=student,
            answers=item.answers,
            language_code=item.language_code,
            input_mode=item.input_mode,
            client_submission_id=item.client_submission_id,
            offline_created_at=item.offline_created_at,
            accessibility_snapshot=item.accessibility_snapshot,
        )
        accepted.append(
            {
                "client_id": item.client_submission_id,
                "submission_id": str(submission.id),
                "status": submission.status,
            }
        )
    return {"accepted": accepted, "rejected": rejected}


@router.get("/assessments/{assessment_id}/submissions")
def list_submissions(assessment_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> list[dict]:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None or assessment.school_id != principal.school_id_required:
        raise NotFound("Assessment not found")
    rows = db.execute(
        select(Submission, Student)
        .join(Student, Student.id == Submission.student_id)
        .where(Submission.assessment_id == assessment_id)
        .order_by(Submission.created_at.desc())
    ).all()
    return [
        {**serializers.submission_out(s), "student_name": student.display_name}
        for s, student in rows
    ]


@router.get("/submissions/{submission_id}")
def get_submission(submission_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    submission = db.get(Submission, submission_id)
    if submission is None or submission.school_id != principal.school_id_required:
        raise NotFound("Submission not found")
    if principal.role == UserRole.STUDENT.value:
        student = _student_for(db, principal)
        if submission.student_id != student.id:
            raise Forbidden("You can only view your own submissions")
    return serializers.submission_out(submission)


# ------------------------------------------------------------------ mastery
@router.get("/mastery")
def my_mastery(
    principal: StudentOnly, db: DbSession
) -> dict:
    student = _student_for(db, principal)
    records = list(
        db.scalars(
            select(MasteryRecord)
            .where(MasteryRecord.student_id == student.id)
            .order_by(MasteryRecord.mastery_score)
        ).all()
    )
    return {
        "student_id": str(student.id),
        "records": [serializers.mastery_out(r) for r in records],
        "recommendations": adaptive.recommendations_for(db, student=student),
        "thresholds": {
            "foundational_below": settings.mastery_foundational_threshold,
            "guided_below": settings.mastery_guided_threshold,
        },
        "method": "EMA; quality-weighted; repeated submissions of the same assessment receive lower weight.",
        "ema_alpha": settings.mastery_ema_alpha,
    }


@router.get("/students/{student_id}/mastery")
def student_mastery(student_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> dict:
    student = db.get(Student, student_id)
    if student is None or student.school_id != principal.school_id_required:
        raise NotFound("Student not found")
    records = list(
        db.scalars(
            select(MasteryRecord)
            .where(MasteryRecord.student_id == student.id)
            .order_by(MasteryRecord.mastery_score)
        ).all()
    )
    return {
        "student_id": str(student.id),
        "student_name": student.display_name,
        "records": [serializers.mastery_out(r) for r in records],
        "recommendations": adaptive.recommendations_for(db, student=student),
        "method": "EMA; quality-weighted; repeated submissions of the same assessment receive lower weight.",
        "ema_alpha": settings.mastery_ema_alpha,
        "thresholds": {
            "foundational_below": settings.mastery_foundational_threshold,
            "guided_below": settings.mastery_guided_threshold,
        },
    }


@router.get("/interventions")
def list_interventions(
    principal: TeacherOrAdmin,
    db: DbSession,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> list[dict]:
    query = select(Intervention).where(Intervention.school_id == principal.school_id_required)
    if status_filter:
        query = query.where(Intervention.status == status_filter)
    rows = db.scalars(query.order_by(Intervention.created_at.desc()).limit(100)).all()
    students = {
        s.id: s.display_name
        for s in db.scalars(select(Student).where(Student.id.in_([r.student_id for r in rows]))).all()
    } if rows else {}
    return [
        {**serializers.intervention_out(r), "student_name": students.get(r.student_id)}
        for r in rows
    ]


@router.patch("/interventions/{intervention_id}")
def update_intervention(
    intervention_id: uuid.UUID, payload: dict, principal: TeacherOrAdmin, db: DbSession
) -> dict:
    intervention = db.get(Intervention, intervention_id)
    if intervention is None or intervention.school_id != principal.school_id_required:
        raise NotFound("Intervention not found")
    new_status = str(payload.get("status") or "")
    if new_status not in {"open", "actioned", "dismissed"}:
        raise NotFound("Unknown status")
    intervention.status = new_status
    if new_status != "open":
        from app.core.security import utcnow

        intervention.actioned_by = principal.user_id
        intervention.actioned_at = utcnow().isoformat()
    db.flush()
    return serializers.intervention_out(intervention)


@router.get("/classroom/performance")
def classroom_performance(principal: TeacherOrAdmin, db: DbSession) -> dict:
    """Real aggregation over submissions - no fabricated analytics."""
    school_id = principal.school_id_required
    rows = db.execute(
        select(
            Submission.assessment_id,
            func.avg(Submission.percentage),
            func.count(Submission.id),
        )
        .where(Submission.school_id == school_id)
        .group_by(Submission.assessment_id)
    ).all()
    assessments = {
        a.id: a
        for a in db.scalars(
            select(Assessment).where(Assessment.id.in_([r[0] for r in rows]))
        ).all()
    } if rows else {}

    by_assessment = [
        {
            "assessment_id": str(aid),
            "title": assessments[aid].title if aid in assessments else "Unknown",
            "topic": assessments[aid].topic if aid in assessments else None,
            "average_percentage": round(float(avg or 0), 2),
            "submissions": int(count),
        }
        for aid, avg, count in rows
    ]

    mastery_counts = dict(
        db.execute(
            select(MasteryRecord.level, func.count())
            .where(MasteryRecord.school_id == school_id)
            .group_by(MasteryRecord.level)
        ).all()
    )
    flagged = db.scalar(
        select(func.count())
        .select_from(MasteryRecord)
        .where(MasteryRecord.school_id == school_id, MasteryRecord.intervention_flagged.is_(True))
    )

    return {
        "by_assessment": sorted(by_assessment, key=lambda r: r["submissions"], reverse=True),
        "mastery_distribution": {
            MasteryLevel.FOUNDATIONAL.value: int(mastery_counts.get(MasteryLevel.FOUNDATIONAL.value, 0)),
            MasteryLevel.GUIDED.value: int(mastery_counts.get(MasteryLevel.GUIDED.value, 0)),
            MasteryLevel.ADVANCED.value: int(mastery_counts.get(MasteryLevel.ADVANCED.value, 0)),
        },
        "learners_needing_support": int(flagged or 0),
        "adaptive_policy": {
            "foundational_below": settings.mastery_foundational_threshold,
            "guided_below": settings.mastery_guided_threshold,
            "base_ema_alpha": settings.mastery_ema_alpha,
            "quality_weight": "assessment-specific, from 0 to 1",
            "repeat_discount": "base alpha / (1 + 0.5 × earlier attempts on the same assessment)",
            "initial_score": "neutral 0.5 adjusted toward the observed score by assessment quality",
        },
    }

