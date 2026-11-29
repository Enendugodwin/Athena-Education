"""Small class roll-call request schemas."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class AttendanceEntryIn(BaseModel):
    student_id: uuid.UUID
    status: Literal["present", "late", "absent", "excused", "not_recorded"]
    note: str | None = Field(default=None, max_length=240)


class AttendanceBatchIn(BaseModel):
    attendance_date: date
    entries: list[AttendanceEntryIn] = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def _unique_students(self) -> AttendanceBatchIn:
        ids = [entry.student_id for entry in self.entries]
        if len(ids) != len(set(ids)):
            raise ValueError("Each learner may appear only once in a roll-call")
        return self
