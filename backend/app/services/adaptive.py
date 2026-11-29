"""Adaptive learning engine.

Explainable rules first: an exponentially weighted mastery score per topic,
three configurable bands, spaced review, and teacher-facing recommendations.
The engine never diagnoses a learner and never makes a consequential decision
about progression on its own.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.base import MasteryLevel
from app.models.learning import Intervention, MasteryRecord, Submission
from app.services.grading import ItemResult


def _level(score: float) -> str:
    if score < settings.mastery_foundational_threshold:
        return MasteryLevel.FOUNDATIONAL.value
    if score < settings.mastery_guided_threshold:
        return MasteryLevel.GUIDED.value
    return MasteryLevel.ADVANCED.value


def _trend(previous: float, current: float) -> str:
    delta = current - previous
    if delta > 0.08:
        return "improving"
    if delta < -0.08:
        return "declining"
    return "stable"


def mastery_dict(record: MasteryRecord) -> dict:
    return {
        "topic": record.topic,
        "subject": record.subject,
        "mastery_score": round(record.mastery_score, 4),
        "level": record.level,
        "attempts": record.attempts,
        "trend": record.trend,
        "intervention_flagged": record.intervention_flagged,
        "next_review_at": record.next_review_at.isoformat() if record.next_review_at else None,
    }


def apply_submission(
    db: Session,
    *,
    school_id: uuid.UUID,
    student_id: uuid.UUID,
    submission: Submission,
    assessment,
    results: list[ItemResult],
    percentage: float,
) -> list[MasteryRecord]:
    """Update topic-level mastery from item results. Fully explainable."""
    by_topic: dict[str, list[ItemResult]] = {}
    for result in results:
        topic = (result.topic_tag or assessment.topic).strip()
        by_topic.setdefault(topic, []).append(result)

    touched: list[MasteryRecord] = []
    now = datetime.now(UTC)
    for topic, topic_results in by_topic.items():
        earned = sum(r.awarded for r in topic_results)
        possible = sum(r.points for r in topic_results) or 1.0
        observed = max(0.0, min(1.0, earned / possible))

        record = db.scalar(
            select(MasteryRecord).where(
                MasteryRecord.student_id == student_id,
                MasteryRecord.subject == assessment.subject,
                MasteryRecord.topic == topic,
            )
        )
        previous_history = list(record.history or []) if record is not None else []
        repeated_on_assessment = sum(
            1 for entry in previous_history if entry.get("assessment_id") == str(assessment.id)
        )
        quality_weight = max(0.0, min(1.0, float(getattr(assessment, "quality_weight", 1.0))))
        effective_alpha = settings.mastery_ema_alpha * quality_weight / (1 + 0.5 * repeated_on_assessment)
        if record is None:
            # Unknown mastery is neutral; lower-quality evidence moves the estimate less.
            calibrated = 0.5 + quality_weight * (observed - 0.5)
            record = MasteryRecord(
                school_id=school_id,
                student_id=student_id,
                subject=assessment.subject,
                topic=topic,
                mastery_score=round(calibrated, 4),
                attempts=1,
                level=_level(observed),
                history=[{
                    "at": now.isoformat(),
                    "observed": round(observed, 4),
                    "mastery": round(calibrated, 4),
                    "assessment_id": str(assessment.id),
                    "assessment_quality_weight": quality_weight,
                    "effective_alpha": round(effective_alpha, 4),
                    "repeat_number": 1,
                    "submission_id": str(submission.id),
                }],
            )
            db.add(record)
            db.flush()
        else:
            previous = record.mastery_score
            record.mastery_score = round((1 - effective_alpha) * previous + effective_alpha * observed, 4)
            record.attempts += 1
            record.trend = _trend(previous, record.mastery_score)
            record.level = _level(record.mastery_score)
            record.history = previous_history[-19:] + [{
                "at": now.isoformat(),
                "observed": round(observed, 4),
                "mastery": record.mastery_score,
                "assessment_id": str(assessment.id),
                "assessment_quality_weight": quality_weight,
                "effective_alpha": round(effective_alpha, 4),
                "repeat_number": repeated_on_assessment + 1,
                "submission_id": str(submission.id),
            }]

        record.last_assessment_id = assessment.id
        record.correct_streak = record.correct_streak + 1 if observed >= 0.8 and quality_weight >= 0.5 else 0
        # Spaced review: sooner for weaker topics.
        days = (
            settings.mastery_spacing_days
            if record.level == MasteryLevel.FOUNDATIONAL.value
            else settings.mastery_spacing_days * 2
            if record.level == MasteryLevel.GUIDED.value
            else settings.mastery_spacing_days * 4
        )
        record.next_review_at = now + timedelta(days=days)
        record.intervention_flagged = record.level == MasteryLevel.FOUNDATIONAL.value

        if record.intervention_flagged:
            _ensure_intervention(db, school_id=school_id, record=record, submission=submission)

        touched.append(record)

    db.flush()
    return touched


def _ensure_intervention(db: Session, *, school_id: uuid.UUID, record: MasteryRecord, submission: Submission) -> None:
    existing = db.scalar(
        select(Intervention).where(
            Intervention.student_id == record.student_id,
            Intervention.topic == record.topic,
            Intervention.status == "open",
        )
    )
    if existing:
        existing.payload = {
            **(existing.payload or {}),
            "latest_mastery": record.mastery_score,
            "submission_id": str(submission.id),
        }
        return
    db.add(
        Intervention(
            school_id=school_id,
            student_id=record.student_id,
            mastery_record_id=record.id,
            kind="reteach_foundational",
            topic=record.topic,
            rationale=(
                f"Mastery on '{record.topic}' is {record.mastery_score:.0%}, below the "
                f"{settings.mastery_foundational_threshold:.0%} foundational threshold. "
                "A short re-teach with a simpler example is recommended."
            ),
            payload={
                "mastery": record.mastery_score,
                "level": record.level,
                "submission_id": str(submission.id),
                "suggested_action": "generate_simplified_explanation",
            },
        )
    )
    db.flush()


def recommendations_for(db: Session, *, student) -> list[dict]:
    """Deterministic, explainable recommendations from the mastery profile."""
    records = list(
        db.scalars(
            select(MasteryRecord)
            .where(MasteryRecord.student_id == student.id)
            .order_by(MasteryRecord.mastery_score)
        ).all()
    )
    out: list[dict] = []
    now = datetime.now(UTC)
    for record in records:
        if record.mastery_score < settings.mastery_foundational_threshold:
            out.append(
                {
                    "kind": "reteach",
                    "topic": record.topic,
                    "subject": record.subject,
                    "priority": "high",
                    "message": (
                        f"Start again with a simpler explanation of {record.topic}. "
                        "The lesson will use shorter sentences and one everyday example."
                    ),
                    "reason": f"mastery {record.mastery_score:.0%} < {settings.mastery_foundational_threshold:.0%}",
                }
            )
        elif record.mastery_score < settings.mastery_guided_threshold:
            out.append(
                {
                    "kind": "guided_practice",
                    "topic": record.topic,
                    "subject": record.subject,
                    "priority": "medium",
                    "message": f"Practise {record.topic} with guided questions and immediate feedback.",
                    "reason": f"mastery {record.mastery_score:.0%} in the guided band",
                }
            )
        else:
            out.append(
                {
                    "kind": "extend",
                    "topic": record.topic,
                    "subject": record.subject,
                    "priority": "low",
                    "message": f"You are ready for a harder challenge on {record.topic}.",
                    "reason": f"mastery {record.mastery_score:.0%} above the advanced threshold",
                }
            )
        if record.next_review_at and record.next_review_at <= now:
            out.append(
                {
                    "kind": "review_due",
                    "topic": record.topic,
                    "subject": record.subject,
                    "priority": "medium",
                    "message": f"Time to revisit {record.topic} - a short review will keep it strong.",
                    "reason": "spaced review scheduled",
                }
            )
    if not out:
        out.append(
            {
                "kind": "start",
                "topic": None,
                "subject": None,
                "priority": "low",
                "message": "Complete a lesson and its check questions to unlock personalised recommendations.",
                "reason": "no mastery data yet",
            }
        )
    return out


def difficulty_for(db: Session, *, student_id: uuid.UUID, subject: str, topic: str) -> str:
    record = db.scalar(
        select(MasteryRecord).where(
            MasteryRecord.student_id == student_id,
            MasteryRecord.subject == subject,
            MasteryRecord.topic == topic,
        )
    )
    if record is None:
        return "standard"
    if record.mastery_score < settings.mastery_foundational_threshold:
        return "foundational"
    if record.mastery_score >= settings.mastery_guided_threshold:
        return "advanced"
    return "standard"


def missed_concepts(results: list[ItemResult]) -> list[str]:
    return [r.topic_tag or r.expected for r in results if not r.correct][:6]
