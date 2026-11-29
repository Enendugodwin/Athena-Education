"""Schemas for lessons, generation, uploads, translations and assessments."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.base import BlockType

BlockTypeLiteral = Literal[
    "introduction",
    "objectives",
    "explanation",
    "example",
    "diagram",
    "activity",
    "exercise",
    "summary",
    "resources",
    "note",
]


class BlockIn(BaseModel):
    block_key: str | None = None
    block_type: BlockTypeLiteral = "explanation"
    heading: str | None = Field(default=None, max_length=300)
    body: str = Field(default="", max_length=20000)
    structured: dict = Field(default_factory=dict)
    accessibility: dict = Field(default_factory=dict)


class LessonGenerateRequest(BaseModel):
    subject: str = Field(min_length=2, max_length=80)
    topic: str = Field(min_length=2, max_length=200)
    grade_level: str = Field(min_length=1, max_length=32)
    objectives: list[str] = Field(default_factory=list, max_length=12)
    duration_minutes: int = Field(default=40, ge=5, le=180)
    curriculum: str | None = Field(default=None, max_length=120)
    difficulty: Literal["foundational", "standard", "advanced"] = "standard"
    language: str = Field(default="en", max_length=16)
    auto_translate: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("objectives")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        return [item.strip() for item in v if item and item.strip()]


class LessonCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    subject: str = Field(min_length=2, max_length=80)
    topic: str = Field(min_length=2, max_length=200)
    grade_level: str = Field(min_length=1, max_length=32)
    source_language: str = Field(default="en", max_length=16)
    curriculum: str | None = Field(default=None, max_length=120)
    objectives: list[str] = Field(default_factory=list, max_length=12)
    summary: str | None = Field(default=None, max_length=2000)
    duration_minutes: int = Field(default=40, ge=5, le=180)
    difficulty: Literal["foundational", "standard", "advanced"] = "standard"
    blocks: list[BlockIn] = Field(default_factory=list, max_length=60)


class LessonUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=300)
    subject: str | None = Field(default=None, max_length=80)
    topic: str | None = Field(default=None, max_length=200)
    grade_level: str | None = Field(default=None, max_length=32)
    curriculum: str | None = Field(default=None, max_length=120)
    tags: list[str] | None = Field(default=None, max_length=12)


class VersionCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    summary: str | None = Field(default=None, max_length=4000)
    objectives: list[str] = Field(default_factory=list, max_length=12)
    duration_minutes: int = Field(default=40, ge=5, le=180)
    difficulty: Literal["foundational", "standard", "advanced"] = "standard"
    blocks: list[BlockIn] = Field(default_factory=list, max_length=60)
    change_note: str | None = Field(default=None, max_length=400)

    @model_validator(mode="after")
    def _needs_blocks(self) -> VersionCreateRequest:
        if not self.blocks:
            raise ValueError("A version must contain at least one block")
        return self


class AssignRequest(BaseModel):
    class_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    due_date: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def _one_target(self) -> AssignRequest:
        if not self.class_id and not self.student_id:
            raise ValueError("Provide class_id or student_id")
        return self


class SimplifyRequest(BaseModel):
    student_id: uuid.UUID
    language: str | None = Field(default=None, max_length=16)


class TranslateRequest(BaseModel):
    languages: list[str] = Field(min_length=1, max_length=12)
    force: bool = False

    @field_validator("languages")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        seen: list[str] = []
        for code in v:
            code = code.strip()
            if code and code not in seen:
                seen.append(code)
        if not seen:
            raise ValueError("At least one language code is required")
        return seen


class TranslationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    objectives: list[str] | None = None
    summary: str | None = Field(default=None, max_length=4000)
    blocks: list[dict] | None = Field(default=None, max_length=80)


class ReviewRequest(BaseModel):
    decision: Literal["approved", "changes_requested", "rejected"]
    notes: str | None = Field(default=None, max_length=2000)
    checklist: dict = Field(default_factory=dict)


class RubricCriterionIn(BaseModel):
    description: str = Field(min_length=2, max_length=200)
    points: float = Field(ge=0, le=100)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    accepted_answers: list[str] = Field(default_factory=list, max_length=10)
    match_mode: Literal["any", "all"] = "any"

    @model_validator(mode="after")
    def _criterion_has_match(self) -> RubricCriterionIn:
        if not self.keywords and not self.accepted_answers:
            raise ValueError("Each rubric criterion needs a keyword or accepted answer")
        return self


class AssessmentItemIn(BaseModel):
    item_type: Literal["multiple_choice", "short_answer", "true_false", "matching", "ordering"] = (
        "multiple_choice"
    )
    prompt: str = Field(min_length=3, max_length=2000)
    stimulus: str | None = Field(default=None, max_length=4000)
    options: list[str] = Field(default_factory=list, max_length=12)
    correct_answer: dict = Field(default_factory=dict)
    accepted_answers: list[str] = Field(default_factory=list, max_length=20)
    rubric: list[RubricCriterionIn] = Field(default_factory=list, max_length=12)
    partial_credit_policy: Literal["proportional", "all_or_nothing"] = "proportional"
    explanation: str | None = Field(default=None, max_length=2000)
    topic_tag: str | None = Field(default=None, max_length=200)
    points: float = Field(default=1.0, ge=0, le=100)
    accessibility: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _rubric_points_match(self) -> AssessmentItemIn:
        if self.rubric and abs(sum(row.points for row in self.rubric) - self.points) > 0.001:
            raise ValueError("Rubric criterion points must add up to the question points")
        return self


class AssessmentCreate(BaseModel):
    lesson_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=300)
    topic: str = Field(min_length=2, max_length=200)
    subject: str = Field(min_length=2, max_length=80)
    language_code: str = Field(default="en", max_length=16)
    difficulty: Literal["foundational", "standard", "advanced"] = "standard"
    passing_score: float = Field(default=0.6, ge=0, le=1)
    quality_weight: float = Field(default=1.0, ge=0, le=1)
    duration_minutes: int = Field(default=20, ge=1, le=180)
    instructions: str | None = Field(default=None, max_length=2000)
    items: list[AssessmentItemIn] = Field(min_length=1, max_length=60)


class AssessmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=300)
    instructions: str | None = Field(default=None, max_length=2000)
    quality_weight: float | None = Field(default=None, ge=0, le=1)
    items: list[AssessmentItemIn] | None = Field(default=None, min_length=1, max_length=60)


class AssessmentReviewIn(BaseModel):
    decision: Literal["approved", "changes_requested"]
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _changes_need_note(self) -> AssessmentReviewIn:
        if self.decision == "changes_requested" and not (self.notes or "").strip():
            raise ValueError("Add a short note describing the requested changes")
        return self


class SubmissionIn(BaseModel):
    answers: dict[str, str | list[str] | None]
    language_code: str = Field(default="en", max_length=16)
    input_mode: Literal["keyboard", "touch", "aac", "switch", "voice"] = "keyboard"
    client_submission_id: str | None = Field(default=None, max_length=64)
    offline_created_at: str | None = Field(default=None, max_length=40)
    accessibility_snapshot: dict = Field(default_factory=dict)


class LearningSessionStart(BaseModel):
    lesson_id: uuid.UUID | None = None
    lesson_version_id: uuid.UUID | None = None
    language_code: str = Field(default="en", max_length=16)
    mode: Literal["reading", "audio", "captions", "aac", "assessment"] = "reading"
    accessibility_snapshot: dict = Field(default_factory=dict)
    offline: bool = False


class LearningSessionUpdate(BaseModel):
    seconds_active: int = Field(default=0, ge=0, le=86400)
    blocks_viewed: list[str] = Field(default_factory=list, max_length=200)
    events: list[dict] = Field(default_factory=list, max_length=500)


class TutorAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    lesson_id: uuid.UUID | None = None
    language: str | None = Field(default=None, max_length=16)
    reading_level: Literal["simple", "standard", "advanced"] = "standard"


class AudioRequest(BaseModel):
    language: str = Field(default="en", max_length=16)
    block_keys: list[str] | None = None
    voice: str | None = Field(default=None, max_length=40)


class CaptionRequest(BaseModel):
    language: str = Field(default="en", max_length=16)


ALLOWED_BLOCK_TYPES = {b.value for b in BlockType}
