"""Assessments, submissions, mastery tracking, learning sessions and interventions."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import (
    MasteryLevel,
    SchoolScopedMixin,
    SubmissionStatus,
    TimestampMixin,
    new_uuid,
)


class Assessment(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "assessments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    lesson_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_versions.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    difficulty: Mapped[str] = mapped_column(String(24), nullable=False, default="standard")
    passing_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.6)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    instructions: Mapped[str | None] = mapped_column(Text)
    supports_aac: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    review_notes: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL", name="fk_assessments_reviewed_by_users")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quality_weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    generation_meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'in_review', 'approved', 'changes_requested', 'published')", name="ck_assessment_status"),
        CheckConstraint("quality_weight >= 0 AND quality_weight <= 1", name="ck_assessment_quality_weight"),
        Index("ix_assessments_school_lesson", "school_id", "lesson_id"),
    )


class AssessmentItem(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "assessment_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    item_type: Mapped[str] = mapped_column(String(32), nullable=False, default="multiple_choice")
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    stimulus: Mapped[str | None] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    correct_answer: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    accepted_answers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    rubric: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    partial_credit_policy: Mapped[str] = mapped_column(String(24), nullable=False, default="proportional")
    explanation: Mapped[str | None] = mapped_column(Text)
    topic_tag: Mapped[str | None] = mapped_column(String(200))
    points: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    accessibility: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint("assessment_id", "ordinal", name="uq_assessment_item_ordinal"),
        CheckConstraint("partial_credit_policy IN ('proportional', 'all_or_nothing')", name="ck_item_partial_credit"),
        CheckConstraint(
            "item_type IN ('multiple_choice', 'short_answer', 'true_false', 'matching', 'ordering')",
            name="ck_item_type",
        ),
    )


class Submission(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "submissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    answers: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    item_results: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    score: Mapped[float | None] = mapped_column(Float)
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    percentage: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=SubmissionStatus.SUBMITTED.value)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    input_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="keyboard")
    accessibility_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    client_submission_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    offline_created_at: Mapped[str | None] = mapped_column(String(40))
    synced_at: Mapped[str | None] = mapped_column(String(40))
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    graded_at: Mapped[str | None] = mapped_column(String(40))

    __table_args__ = (
        Index("ix_submissions_student_assessment", "student_id", "assessment_id"),
        Index("ix_submissions_school_status", "school_id", "status"),
        Index(
            "ix_submissions_student_created",
            "student_id",
            "created_at",
        ),
    )


class MasteryRecord(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "mastery_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    mastery_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    level: Mapped[str] = mapped_column(String(24), nullable=False, default=MasteryLevel.FOUNDATIONAL.value)
    trend: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    history: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    last_assessment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="SET NULL")
    )
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    intervention_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        UniqueConstraint("student_id", "subject", "topic", name="uq_mastery_topic"),
        Index("ix_mastery_school_topic", "school_id", "topic"),
    )


class LearningSession(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "learning_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="SET NULL"), index=True
    )
    lesson_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_versions.id", ondelete="SET NULL")
    )
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="reading")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seconds_active: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blocks_viewed: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    accessibility_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    offline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    events: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    __table_args__ = (Index("ix_sessions_student_started", "student_id", "started_at"),)


class AttendanceRecord(Base, TimestampMixin, SchoolScopedMixin):
    """Lightweight daily class roll-call; it stores attendance, not diagnoses."""

    __tablename__ = "attendance_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(String(240))
    marked_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("class_id", "student_id", "attendance_date", name="uq_attendance_class_student_day"),
        CheckConstraint("status IN ('present', 'late', 'absent', 'excused')", name="ck_attendance_status"),
        Index("ix_attendance_school_day", "school_id", "attendance_date"),
    )


class Intervention(Base, TimestampMixin, SchoolScopedMixin):
    """Teacher-facing recommendation produced by the adaptive engine (never auto-applied)."""

    __tablename__ = "interventions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mastery_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mastery_records.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    actioned_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    actioned_at: Mapped[str | None] = mapped_column(String(40))

    __table_args__ = (Index("ix_interventions_school_status", "school_id", "status"),)


class AacBoard(Base, TimestampMixin, SchoolScopedMixin):
    """AAC / symbol board used by non-speaking learners."""

    __tablename__ = "aac_boards"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    owner_student_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    grid_columns: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    symbols: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (Index("ix_aac_school_owner", "school_id", "owner_student_id"),)


class AccessibilityProfile(Base, TimestampMixin, SchoolScopedMixin):
    """User-controlled assistive preferences. Multiple modalities may be combined.

    No medical diagnosis is required or stored.
    """

    __tablename__ = "accessibility_profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False, default="My settings")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # vision
    screen_reader_optimized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    high_contrast: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    font_scale: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    audio_descriptions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    math_accessible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # hearing
    captions_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    transcripts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    caption_size: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    visual_notifications: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sign_language_code: Mapped[str | None] = mapped_column(String(40))

    # speech
    aac_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    aac_board_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("aac_boards.id", ondelete="SET NULL")
    )
    text_only_input: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tts_output: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    voice_input_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # general
    reduced_motion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    keyboard_navigation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    simplified_language: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extended_time: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    preferred_pace: Mapped[str] = mapped_column(String(24), nullable=False, default="standard")
    preferred_format: Mapped[str] = mapped_column(String(24), nullable=False, default="text")
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    extras: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    __table_args__ = (Index("ix_accessibility_user", "user_id"),)


__all__ = [
    "Assessment",
    "AssessmentItem",
    "Submission",
    "MasteryRecord",
    "LearningSession",
    "AttendanceRecord",
    "Intervention",
    "AacBoard",
    "AccessibilityProfile",
    "SubmissionStatus",
]

