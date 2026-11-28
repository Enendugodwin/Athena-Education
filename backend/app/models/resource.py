"""Resource inventory, redistribution and sustainability accounting (Module E)."""

from __future__ import annotations

import uuid
from datetime import datetime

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
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import SchoolScopedMixin, TimestampMixin, TransferStatus, new_uuid


class Resource(Base, TimestampMixin):
    """Global catalogue of educational resource types (textbook, kit, device...)."""

    __tablename__ = "resources"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="textbook")
    subject: Mapped[str | None] = mapped_column(String(80))
    grade_level: Mapped[str | None] = mapped_column(String(32))
    isbn: Mapped[str | None] = mapped_column(String(32))
    unit: Mapped[str] = mapped_column(String(24), nullable=False, default="copy")
    unit_weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    unit_value_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    co2e_per_unit_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    description: Mapped[str | None] = mapped_column(Text)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (Index("ix_resources_category_subject", "category", "subject"),)


class Inventory(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "inventory"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    needed_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    condition: Mapped[str] = mapped_column(String(24), nullable=False, default="good")
    location: Mapped[str | None] = mapped_column(String(160))
    reorder_level: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    last_counted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(String(400))

    __table_args__ = (
        UniqueConstraint("school_id", "resource_id", "condition", name="uq_inventory_entry"),
        CheckConstraint("quantity >= 0 AND needed_quantity >= 0", name="ck_inventory_non_negative"),
        CheckConstraint("condition IN ('new', 'good', 'fair', 'poor')", name="ck_inventory_condition"),
        Index("ix_inventory_school_resource", "school_id", "resource_id"),
    )


class ResourceTransfer(Base, TimestampMixin, SchoolScopedMixin):
    """Surplus -> shortage movement. Never executed automatically."""

    __tablename__ = "resource_transfers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True
    )
    to_school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=TransferStatus.RECOMMENDED.value)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    distance_km: Mapped[float | None] = mapped_column(Float)
    match_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rationale: Mapped[str | None] = mapped_column(Text)
    match_factors: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    transport_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="road")
    recommended_by: Mapped[str] = mapped_column(String(32), nullable=False, default="engine")
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(400))
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_transfer_quantity"),
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s.value}'" for s in TransferStatus) + ")",
            name="ck_transfer_status",
        ),
        Index("ix_transfers_school_status", "school_id", "status"),
        Index("ix_transfers_to_school", "to_school_id", "status"),
    )


class SustainabilityEvent(Base, TimestampMixin, SchoolScopedMixin):
    """Auditable ledger of impact. Only ``verified`` events count as realised impact."""

    __tablename__ = "sustainability_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    transfer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resource_transfers.id", ondelete="SET NULL"), index=True
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="SET NULL")
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    co2e_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    value_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    notes: Mapped[str | None] = mapped_column(String(400))
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('transfer_completed', 'reuse', 'recycling', 'shortage_avoided', 'disposal_avoided')",
            name="ck_sustainability_type",
        ),
        Index("ix_sustainability_school_type", "school_id", "event_type"),
    )


__all__ = ["Resource", "Inventory", "ResourceTransfer", "SustainabilityEvent", "TransferStatus"]
