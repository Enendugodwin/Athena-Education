"""Canonical lesson architecture, versions, translations, assets and RAG chunks."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import settings
from app.core.db import Base
from app.models.base import (
    AssetKind,
    BlockType,
    LessonStatus,
    SchoolScopedMixin,
    TimestampMixin,
    VariantStatus,
    new_uuid,
)


class Lesson(Base, TimestampMixin, SchoolScopedMixin):
    """Stable lesson identity. Content always lives in a version."""

    __tablename__ = "lessons"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    grade_level: Mapped[str] = mapped_column(String(32), nullable=False)
    curriculum: Mapped[str | None] = mapped_column(String(120))
    source_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=LessonStatus.DRAFT.value)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_versions.id", ondelete="SET NULL", use_alter=True)
    )
    origin: Mapped[str] = mapped_column(String(24), nullable=False, default="ai_generated")
    generation_meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(48)), nullable=False, default=list)
    published_at: Mapped[str | None] = mapped_column(String(32))

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', 'archived')",
            name="ck_lessons_status",
        ),
        Index("ix_lessons_school_status", "school_id", "status"),
        Index("ix_lessons_school_grade", "school_id", "grade_level"),
    )


class LessonVersion(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "lesson_versions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    objectives: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    difficulty: Mapped[str] = mapped_column(String(24), nullable=False, default="standard")
    summary: Mapped[str | None] = mapped_column(Text)
    source_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    accessibility_meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=LessonStatus.DRAFT.value)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[str | None] = mapped_column(String(32))
    change_note: Mapped[str | None] = mapped_column(String(400))
    derived_from_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("lesson_versions.id", ondelete="SET NULL"),
    )

    __table_args__ = (
        UniqueConstraint("lesson_id", "version", name="uq_lesson_version"),
        Index("ix_lesson_versions_lesson_status", "lesson_id", "status"),
    )


class ContentBlock(Base, TimestampMixin, SchoolScopedMixin):
    """One ordered, typed block of the canonical lesson."""

    __tablename__ = "content_blocks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    lesson_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("lesson_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    block_key: Mapped[str] = mapped_column(String(64), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    block_type: Mapped[str] = mapped_column(String(32), nullable=False)
    heading: Mapped[str | None] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    structured: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    accessibility: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("lesson_version_id", "block_key", name="uq_block_key"),
        Index("ix_blocks_version_ordinal", "lesson_version_id", "ordinal"),
        CheckConstraint(
            "block_type IN (" + ", ".join(f"'{b.value}'" for b in BlockType) + ")",
            name="ck_block_type",
        ),
    )


class LessonTranslation(Base, TimestampMixin, SchoolScopedMixin):
    """Localised variant of one canonical version, at block granularity."""

    __tablename__ = "lesson_translations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lesson_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    language_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("language_catalog.code", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=VariantStatus.DRAFT.value)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    objectives: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    summary: Mapped[str | None] = mapped_column(Text)
    blocks: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    provider: Mapped[str | None] = mapped_column(String(60))
    model: Mapped[str | None] = mapped_column(String(80))
    completeness: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quality_report: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    glossary_applied: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[str | None] = mapped_column(String(32))
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("lesson_version_id", "language_code", name="uq_translation_lang"),
        Index("ix_translations_school_lang_status", "school_id", "language_code", "status"),
    )


class LessonAsset(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "lesson_assets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lesson_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_versions.id", ondelete="CASCADE"), index=True
    )
    block_key: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    storage_key: Mapped[str | None] = mapped_column(String(500))
    mime_type: Mapped[str | None] = mapped_column(String(120))
    byte_size: Mapped[int | None] = mapped_column(Integer)
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    transcript: Mapped[str | None] = mapped_column(Text)
    alt_text: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(60))
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_by: Mapped[str | None] = mapped_column(String(200))
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (
        CheckConstraint(
            "kind IN (" + ", ".join(f"'{k.value}'" for k in AssetKind) + ")", name="ck_asset_kind"
        ),
        Index("ix_assets_lesson_kind_lang", "lesson_id", "kind", "language_code"),
    )


class LessonChunk(Base, TimestampMixin, SchoolScopedMixin):
    """Retrieval unit for the AI tutor (RAG), with an embedding vector."""

    __tablename__ = "lesson_chunks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lesson_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_versions.id", ondelete="CASCADE"), nullable=False
    )
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    block_key: Mapped[str | None] = mapped_column(String(64))
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding: Mapped[list[float]] = mapped_column(
        ARRAY(Float), nullable=False, default=list
    )
    embedding_model: Mapped[str] = mapped_column(String(80), nullable=False, default="offline-hash")
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (Index("ix_chunks_lesson_lang", "lesson_id", "language_code"),)


class LessonAssignment(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "lesson_assignments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("classes.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    due_date: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint("class_id IS NOT NULL OR student_id IS NOT NULL", name="ck_assignment_target"),
        Index("ix_assignments_lesson", "lesson_id"),
    )


DEFAULT_EMBEDDING_DIMENSIONS = settings.embedding_dimensions
