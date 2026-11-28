"""Education Intelligence: organizer datasets as queryable indicators.

These are **aggregate national statistics**, never individual learner data. They are
kept in their own tables so nothing here can be mistaken for a student record, and
they are not tenant-scoped: the same indicator series is valid for every school.
"""

from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
from app.models.base import TimestampMixin, new_uuid


class DatasetRegistry(Base, TimestampMixin):
    """Provenance for each source file. Nothing is imported without one of these."""

    __tablename__ = "dataset_registry"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    dataset_name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_organization: Mapped[str | None] = mapped_column(String(200))
    source_description: Mapped[str | None] = mapped_column(Text)
    licence: Mapped[str | None] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(String(600))
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_value_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    import_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    imported_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    quality_report: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (
        CheckConstraint(
            "import_status IN ('pending', 'succeeded', 'partial', 'failed')",
            name="ck_dataset_import_status",
        ),
    )


class CountryCatalog(Base, TimestampMixin):
    """Country or entity. Aggregates are kept but flagged, never treated as countries."""

    __tablename__ = "country_catalog"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    country_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    country_name: Mapped[str] = mapped_column(String(200), nullable=False)
    standardized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    region: Mapped[str | None] = mapped_column(String(80))
    subregion: Mapped[str | None] = mapped_column(String(80))
    is_country: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    code_was_missing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (Index("ix_country_catalog_name", "standardized_name"),)


class IndicatorCatalog(Base, TimestampMixin):
    """Definition, unit and measurement type, so values are never compared naively."""

    __tablename__ = "indicator_catalog"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    indicator_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    indicator_name: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    measurement_type: Mapped[str] = mapped_column(String(40), nullable=False)
    sex_disaggregation: Mapped[str] = mapped_column(String(16), nullable=False, default="total")
    source_column: Mapped[str | None] = mapped_column(String(300))
    methodology: Mapped[str | None] = mapped_column(Text)
    definition: Mapped[str | None] = mapped_column(Text)
    higher_is_better: Mapped[bool | None] = mapped_column(Boolean)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (Index("ix_indicator_catalog_category", "category"),)


class EducationObservation(Base, TimestampMixin):
    """One value: entity + indicator + year. Missing values are simply absent."""

    __tablename__ = "education_observations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("country_catalog.id", ondelete="CASCADE"), nullable=False
    )
    indicator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("indicator_catalog.id", ondelete="CASCADE"), nullable=False
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dataset_registry.id", ondelete="RESTRICT"), nullable=False
    )
    original_value: Mapped[str | None] = mapped_column(String(64))
    quality_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ok")
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint("entity_id", "indicator_id", "year", name="uq_observation_point"),
        CheckConstraint("year >= 1800 AND year <= 2100", name="ck_observation_year"),
        Index("ix_observations_indicator_year", "indicator_id", "year"),
        Index("ix_observations_entity_indicator", "entity_id", "indicator_id"),
    )


class IndicatorInsight(Base, TimestampMixin):
    """Deterministic finding with the observations behind it. AI explains, never invents."""

    __tablename__ = "indicator_insights"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    insight_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    indicator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("indicator_catalog.id", ondelete="CASCADE")
    )
    entity_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    observation_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    years: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    methodology: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False, default="high")
    magnitude: Mapped[float | None] = mapped_column(Float)
    generated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("confidence IN ('high', 'medium', 'low')", name="ck_insight_confidence"),
        Index("ix_insights_type_generated", "insight_type", "generated_at"),
    )


class AnalystQuery(Base, TimestampMixin):
    """Audit trail for the AI education analyst: question, evidence, answer."""

    __tablename__ = "analyst_queries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="SET NULL")
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str | None] = mapped_column(String(48))
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    provider: Mapped[str | None] = mapped_column(String(60))
    degraded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (Index("ix_analyst_queries_user_created", "user_id", "created_at"),)


__all__ = [
    "DatasetRegistry",
    "CountryCatalog",
    "IndicatorCatalog",
    "EducationObservation",
    "IndicatorInsight",
    "AnalystQuery",
]
