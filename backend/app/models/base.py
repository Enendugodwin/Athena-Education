"""Shared model primitives and enumerations."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def new_uuid() -> uuid.UUID:
    return uuid.uuid4()


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SchoolScopedMixin:
    """Denormalised tenant key so Row Level Security can be enforced directly."""

    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True
    )


class UserRole(StrEnum):
    PLATFORM_ADMIN = "platform_admin"
    SCHOOL_ADMIN = "school_admin"
    TEACHER = "teacher"
    STUDENT = "student"


class LessonStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class VariantStatus(StrEnum):
    DRAFT = "draft"
    MACHINE_TRANSLATED = "machine_translated"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"


class BlockType(StrEnum):
    INTRODUCTION = "introduction"
    OBJECTIVES = "objectives"
    EXPLANATION = "explanation"
    EXAMPLE = "example"
    DIAGRAM = "diagram"
    ACTIVITY = "activity"
    EXERCISE = "exercise"
    SUMMARY = "summary"
    RESOURCES = "resources"
    NOTE = "note"


class AssetKind(StrEnum):
    AUDIO = "audio"
    CAPTIONS = "captions"
    TRANSCRIPT = "transcript"
    IMAGE = "image"
    DIAGRAM = "diagram"
    SIGN_LANGUAGE = "sign_language"
    DOCUMENT = "document"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_APPROVAL = "awaiting_approval"


class Capability(StrEnum):
    TEXT_TRANSLATION = "text_translation"
    TEXT_TO_SPEECH = "text_to_speech"
    SPEECH_RECOGNITION = "speech_recognition"
    CONTENT_VALIDATION = "content_validation"
    SIGN_LANGUAGE = "sign_language"
    HUMAN_REVIEWERS = "human_reviewers"


class SupportLevel(StrEnum):
    # LEVEL 1 text, LEVEL 2 multimodal, LEVEL 3 educationally validated
    NONE = "none"
    LEVEL_1 = "level_1"
    LEVEL_2 = "level_2"
    LEVEL_3 = "level_3"


class TransferStatus(StrEnum):
    RECOMMENDED = "recommended"
    REQUESTED = "requested"
    APPROVED = "approved"
    IN_TRANSIT = "in_transit"
    COMPLETED = "completed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class SubmissionStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    GRADED = "graded"
    SYNCED = "synced"
    CONFLICT = "conflict"


class MasteryLevel(StrEnum):
    FOUNDATIONAL = "foundational"
    GUIDED = "guided"
    ADVANCED = "advanced"


class ConsentType(StrEnum):
    GUARDIAN_DATA_PROCESSING = "guardian_data_processing"
    ASSISTIVE_TECHNOLOGY = "assistive_technology"
    AI_PROCESSING = "ai_processing"
    MEDIA_CAPTURE = "media_capture"


def check_in(column: str, values: type[StrEnum]) -> str:
    joined = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IN ({joined})"
