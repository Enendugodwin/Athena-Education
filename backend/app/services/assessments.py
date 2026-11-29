"""Assessment creation, submission, grading and mastery propagation."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.core.security import utcnow
from app.models.base import SubmissionStatus
from app.models.learning import Assessment, AssessmentItem, MasteryRecord, Submission
from app.services import adaptive
from app.services.grading import grade_submission


def create_assessment(
    db: Session,
    *,
    school_id: uuid.UUID,
    created_by: uuid.UUID,
    title: str,
    topic: str,
    subject: str,
    items: list[dict[str, Any]],
    lesson=None,
    language_code: str = "en",
    difficulty: str = "standard",
    instructions: str | None = None,
    passing_score: float = 0.6,
    quality_weight: float = 1.0,
    duration_minutes: int = 20,
    generation_meta: dict | None = None,
) -> Assessment:
    assessment = Assessment(
        school_id=school_id,
        lesson_id=lesson.id if lesson else None,
        lesson_version_id=lesson.current_version_id if lesson else None,
        title=title[:300],
        topic=topic[:200],
        subject=subject[:80],
        language_code=language_code,
        difficulty=difficulty,
        passing_score=passing_score,
        duration_minutes=duration_minutes,
        instructions=instructions,
        status="draft",
        quality_weight=quality_weight,
        created_by=created_by,
        generation_meta=generation_meta or {},
    )
    db.add(assessment)
    db.flush()

    allowed_types = {"multiple_choice", "short_answer", "true_false", "matching", "ordering"}
    for ordinal, raw in enumerate(items, start=1):
        item_type = str(raw.get("item_type") or "multiple_choice")
        if item_type not in allowed_types:
            item_type = "multiple_choice"
        options = raw.get("options") or []
        if isinstance(options, dict):
            options = [f"{k}: {v}" for k, v in options.items()]
        correct = raw.get("correct_answer")
        if not isinstance(correct, dict):
            correct = {"value": correct} if correct is not None else {}
        db.add(
            AssessmentItem(
                school_id=school_id,
                assessment_id=assessment.id,
                ordinal=ordinal,
                item_type=item_type,
                prompt=str(raw.get("prompt") or "")[:2000],
                stimulus=(raw.get("stimulus") or None),
                options=[str(o) for o in options][:12],
                correct_answer=correct,
                accepted_answers=list(raw.get("accepted_answers") or []),
                rubric=list(raw.get("rubric") or []),
                partial_credit_policy=raw.get("partial_credit_policy", "proportional"),
                explanation=raw.get("explanation"),
                topic_tag=(raw.get("topic_tag") or topic)[:200],
                points=float(raw.get("points") or 1.0),
                accessibility=raw.get("accessibility") or {},
            )
        )
    db.flush()
    return assessment


def replace_items(db: Session, *, assessment: Assessment, items: list[dict[str, Any]]) -> None:
    """Replace a draft's items after review feedback; published work is immutable."""
    from sqlalchemy import delete

    db.execute(delete(AssessmentItem).where(AssessmentItem.assessment_id == assessment.id))
    allowed_types = {"multiple_choice", "short_answer", "true_false", "matching", "ordering"}
    for ordinal, raw in enumerate(items, start=1):
        item_type = raw.get("item_type", "multiple_choice")
        if item_type not in allowed_types:
            item_type = "multiple_choice"
        db.add(
            AssessmentItem(
                school_id=assessment.school_id,
                assessment_id=assessment.id,
                ordinal=ordinal,
                item_type=item_type,
                prompt=str(raw.get("prompt") or "")[:2000],
                stimulus=raw.get("stimulus"),
                options=list(raw.get("options") or [])[:12],
                correct_answer=raw.get("correct_answer") or {},
                accepted_answers=list(raw.get("accepted_answers") or []),
                rubric=list(raw.get("rubric") or []),
                partial_credit_policy=raw.get("partial_credit_policy", "proportional"),
                explanation=raw.get("explanation"),
                topic_tag=raw.get("topic_tag") or assessment.topic,
                points=float(raw.get("points", 1.0)),
                accessibility=raw.get("accessibility") or {},
            )
        )
    db.flush()


def items_for(db: Session, assessment_id: uuid.UUID) -> list[AssessmentItem]:
    return list(
        db.scalars(
            select(AssessmentItem)
            .where(AssessmentItem.assessment_id == assessment_id)
            .order_by(AssessmentItem.ordinal)
        ).all()
    )


def submit(
    db: Session,
    *,
    assessment: Assessment,
    student,
    answers: dict,
    language_code: str,
    input_mode: str,
    client_submission_id: str | None,
    offline_created_at: str | None,
    accessibility_snapshot: dict,
) -> tuple[Submission, list[MasteryRecord]]:
    if client_submission_id:
        existing = db.scalar(
            select(Submission).where(Submission.client_submission_id == client_submission_id)
        )
        if existing:
            # Idempotent replay from an offline queue: return the stored result.
            return existing, []

    items = items_for(db, assessment.id)
    if not items:
        raise NotFound("This assessment has no items")
    if assessment.status != "published":
        raise Conflict("This assessment is not published yet")

    results, score, max_score = grade_submission(items, answers)
    percentage = round((score / max_score) * 100, 2) if max_score else 0.0

    attempt = (
        db.scalar(
            select(func.count())
            .select_from(Submission)
            .where(
                Submission.assessment_id == assessment.id,
                Submission.student_id == student.id,
            )
        )
        or 0
    ) + 1

    now = utcnow()
    submission = Submission(
        school_id=assessment.school_id,
        assessment_id=assessment.id,
        student_id=student.id,
        answers=answers,
        item_results=[
            {
                "item_id": r.item_id,
                "ordinal": r.ordinal,
                "correct": r.correct,
                "awarded": r.awarded,
                "points": r.points,
                "expected": r.expected,
                "given": r.given,
                "feedback": r.feedback,
                "topic_tag": r.topic_tag,
            }
            for r in results
        ],
        score=score,
        max_score=max_score,
        percentage=percentage,
        status=SubmissionStatus.GRADED.value,
        language_code=language_code,
        input_mode=input_mode,
        accessibility_snapshot=accessibility_snapshot,
        client_submission_id=client_submission_id,
        offline_created_at=offline_created_at,
        synced_at=now.isoformat() if client_submission_id else None,
        attempt_number=attempt,
        graded_at=now.isoformat(),
    )
    db.add(submission)
    db.flush()

    touched = adaptive.apply_submission(
        db,
        school_id=assessment.school_id,
        student_id=student.id,
        submission=submission,
        assessment=assessment,
        results=results,
        percentage=percentage,
    )
    return submission, touched


def latest_submission(db: Session, *, assessment_id: uuid.UUID, student_id: uuid.UUID) -> Submission | None:
    return db.scalar(
        select(Submission)
        .where(Submission.assessment_id == assessment_id, Submission.student_id == student_id)
        .order_by(Submission.created_at.desc())
    )


def ensure_unique_client_id(db: Session, client_submission_id: str | None) -> None:
    if not client_submission_id:
        return
    if db.scalar(select(Submission.id).where(Submission.client_submission_id == client_submission_id)):
        raise Conflict("This submission was already received")
