"""Schemas for accessibility, AAC, resources and AI platform administration."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AccessibilityProfileIn(BaseModel):
    display_name: str = Field(default="My settings", max_length=120)
    # vision
    screen_reader_optimized: bool = False
    high_contrast: bool = False
    font_scale: float = Field(default=1.0, ge=0.8, le=2.5)
    audio_descriptions: bool = False
    math_accessible: bool = False
    # hearing
    captions_enabled: bool = False
    transcripts_enabled: bool = False
    caption_size: float = Field(default=1.0, ge=0.8, le=2.5)
    visual_notifications: bool = False
    sign_language_code: str | None = Field(default=None, max_length=40)
    # speech
    aac_enabled: bool = False
    aac_board_id: uuid.UUID | None = None
    text_only_input: bool = False
    tts_output: bool = False
    voice_input_enabled: bool = False
    # general
    reduced_motion: bool = False
    keyboard_navigation: bool = False
    simplified_language: bool = False
    extended_time: bool = False
    preferred_pace: Literal["slow", "standard", "fast"] = "standard"
    preferred_format: Literal["text", "audio", "visual", "mixed"] = "text"
    language_code: str = Field(default="en", max_length=16)
    extras: dict = Field(default_factory=dict)


class AacSymbolIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    say: str = Field(default="", max_length=400)
    symbol: str = Field(default="", max_length=16)
    category: str = Field(default="core", max_length=40)
    color: str | None = Field(default=None, max_length=20)


class AacBoardIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    language_code: str = Field(default="en", max_length=16)
    owner_student_id: uuid.UUID | None = None
    is_shared: bool = True
    grid_columns: int = Field(default=4, ge=2, le=8)
    symbols: list[AacSymbolIn] = Field(default_factory=list, max_length=120)


class ResourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=240)
    category: Literal["textbook", "equipment", "device", "furniture", "consumable", "other"] = "textbook"
    subject: str | None = Field(default=None, max_length=80)
    grade_level: str | None = Field(default=None, max_length=32)
    isbn: str | None = Field(default=None, max_length=32)
    unit: str = Field(default="copy", max_length=24)
    unit_weight_kg: float = Field(default=0.5, ge=0, le=500)
    unit_value_usd: float = Field(default=0.0, ge=0, le=1_000_000)
    co2e_per_unit_kg: float = Field(default=0.0, ge=0, le=1000)
    description: str | None = Field(default=None, max_length=2000)


class InventoryUpsert(BaseModel):
    resource_id: uuid.UUID
    quantity: int = Field(default=0, ge=0, le=1_000_000)
    needed_quantity: int = Field(default=0, ge=0, le=1_000_000)
    condition: Literal["new", "good", "fair", "poor"] = "good"
    location: str | None = Field(default=None, max_length=160)
    reorder_level: int = Field(default=5, ge=0, le=100_000)
    priority: int = Field(default=2, ge=1, le=3)
    notes: str | None = Field(default=None, max_length=400)


class InventoryUpdate(BaseModel):
    quantity: int | None = Field(default=None, ge=0, le=1_000_000)
    needed_quantity: int | None = Field(default=None, ge=0, le=1_000_000)
    condition: Literal["new", "good", "fair", "poor"] | None = None
    location: str | None = Field(default=None, max_length=160)
    reorder_level: int | None = Field(default=None, ge=0, le=100_000)
    priority: int | None = Field(default=None, ge=1, le=3)
    notes: str | None = Field(default=None, max_length=400)


class TransferCreate(BaseModel):
    resource_id: uuid.UUID
    to_school_id: uuid.UUID | None = None
    from_school_id: uuid.UUID | None = None
    quantity: int = Field(ge=1, le=100_000)
    priority: int = Field(default=2, ge=1, le=3)
    distance_km: float | None = Field(default=None, ge=0, le=20_000)
    transport_mode: Literal["road", "rail", "air", "courier", "walk"] = "road"
    rationale: str | None = Field(default=None, max_length=1000)


class TransferDecision(BaseModel):
    notes: str | None = Field(default=None, max_length=400)


class RecommendationQuery(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)


class ProviderToggle(BaseModel):
    key: str
    enabled: bool


class CapabilityUpdate(BaseModel):
    level: Literal["none", "level_1", "level_2", "level_3"]
    provider: str | None = Field(default=None, max_length=60)
    quality_note: str | None = Field(default=None, max_length=400)
    reviewer_count: int | None = Field(default=None, ge=0, le=1000)

    @field_validator("provider")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if v else v
