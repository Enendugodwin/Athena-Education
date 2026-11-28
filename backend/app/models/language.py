"""Language catalog, capability registry and glossaries (Module B)."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean,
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
from app.models.base import Capability, SchoolScopedMixin, SupportLevel, TimestampMixin, new_uuid


class Language(Base, TimestampMixin):
    """Registry entry. Presence never implies capability - see ``LanguageCapability``."""

    __tablename__ = "language_catalog"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)  # BCP-47 primary subtag
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    native_name: Mapped[str] = mapped_column(String(120), nullable=False)
    bcp47: Mapped[str] = mapped_column(String(24), nullable=False)
    script: Mapped[str] = mapped_column(String(40), nullable=False, default="Latin")
    direction: Mapped[str] = mapped_column(String(3), nullable=False, default="ltr")
    region: Mapped[str | None] = mapped_column(String(80))
    speakers_millions: Mapped[float | None] = mapped_column(Float)
    is_priority: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1000)
    notes: Mapped[str | None] = mapped_column(Text)


class LanguageCapability(Base, TimestampMixin):
    __tablename__ = "language_capabilities"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    language_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("language_catalog.code", ondelete="CASCADE"), nullable=False, index=True
    )
    capability: Mapped[str] = mapped_column(String(40), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default=SupportLevel.NONE.value)
    provider: Mapped[str | None] = mapped_column(String(60))
    quality_note: Mapped[str | None] = mapped_column(String(400))
    reviewer_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_verified_at: Mapped[str | None] = mapped_column(String(32))

    __table_args__ = (
        UniqueConstraint("language_code", "capability", name="uq_language_capability"),
        Index("ix_lang_cap_capability_level", "capability", "level"),
    )


class LanguageGlossary(Base, TimestampMixin):
    """Subject-specific terminology that translators must preserve verbatim."""

    __tablename__ = "language_glossaries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    language_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("language_catalog.code", ondelete="CASCADE"), nullable=False, index=True
    )
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    term: Mapped[str] = mapped_column(String(200), nullable=False)
    translation: Mapped[str] = mapped_column(String(400), nullable=False)
    part_of_speech: Mapped[str | None] = mapped_column(String(32))
    notes: Mapped[str | None] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        UniqueConstraint("language_code", "subject", "term", name="uq_glossary_term"),
        Index("ix_glossary_lang_subject", "language_code", "subject"),
    )


class SignLanguageAsset(Base, TimestampMixin):
    """Verified sign-language video resources.

    AI generated "signing" is never stored here: records require a named human
    verifier before ``status`` may become ``verified``. Rows with no
    ``school_id`` are part of the shared, network-wide library.
    """

    __tablename__ = "sign_language_assets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    sign_language: Mapped[str] = mapped_column(String(40), nullable=False, default="nsg")  # Nigerian SL
    spoken_language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    term: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    subject: Mapped[str | None] = mapped_column(String(80))
    storage_key: Mapped[str | None] = mapped_column(String(400))
    external_url: Mapped[str | None] = mapped_column(String(600))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="unverified")
    verified_by: Mapped[str | None] = mapped_column(String(200))
    verified_at: Mapped[str | None] = mapped_column(String(32))
    license_note: Mapped[str | None] = mapped_column(String(300))
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    __table_args__ = (Index("ix_sla_term_lang", "term", "sign_language"),)


__all__ = ["Language", "LanguageCapability", "LanguageGlossary", "SignLanguageAsset", "Capability"]
