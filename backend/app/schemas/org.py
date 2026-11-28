"""Request/response schemas: identity, auth and school administration."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.config import settings

Role = Literal["school_admin", "teacher", "student"]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    school_id: uuid.UUID | None = None


class RegisterSchoolRequest(BaseModel):
    school_name: str = Field(min_length=2, max_length=200)
    country: str = Field(default="Nigeria", max_length=80)
    timezone: str = Field(default="Africa/Lagos", max_length=64)
    default_language: str = Field(default="en", max_length=16)
    admin_full_name: str = Field(min_length=2, max_length=200)
    admin_email: EmailStr
    admin_password: str = Field(min_length=settings.password_min_length, max_length=200)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    preferred_language: str
    is_active: bool


class MembershipOut(BaseModel):
    school_id: uuid.UUID
    school_name: str
    role: str


class LoginResponse(BaseModel):
    user: UserOut
    tokens: TokenPair
    memberships: list[MembershipOut]
    school_id: uuid.UUID | None
    role: str


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=settings.password_min_length, max_length=200)
    role: Role
    preferred_language: str = Field(default="en", max_length=16)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    is_active: bool | None = None
    preferred_language: str | None = Field(default=None, max_length=16)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=settings.password_min_length, max_length=200)


class SchoolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    country: str
    region: str | None
    timezone: str
    default_language: str
    is_active: bool


class SchoolUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    country: str | None = Field(default=None, max_length=80)
    region: str | None = Field(default=None, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)
    default_language: str | None = Field(default=None, max_length=16)


class ClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    grade_level: str = Field(min_length=1, max_length=32)
    subject_focus: str | None = Field(default=None, max_length=120)
    teacher_id: uuid.UUID | None = None
    academic_year: str | None = Field(default=None, max_length=16)
    capacity: int = Field(default=60, ge=1, le=300)


class ClassUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    grade_level: str | None = Field(default=None, max_length=32)
    subject_focus: str | None = Field(default=None, max_length=120)
    teacher_id: uuid.UUID | None = None
    capacity: int | None = Field(default=None, ge=1, le=300)


class ClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    grade_level: str
    subject_focus: str | None
    teacher_id: uuid.UUID | None
    join_code: str
    academic_year: str | None
    capacity: int


class EnrollmentCreate(BaseModel):
    student_id: uuid.UUID


class StudentCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=settings.password_min_length, max_length=200)
    display_name: str | None = Field(default=None, max_length=120)
    grade_level: str = Field(min_length=1, max_length=32)
    preferred_language: str = Field(default="en", max_length=16)
    guardian_email: EmailStr | None = None
    class_id: uuid.UUID | None = None
    consent_granted: bool = False


class StudentUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    grade_level: str | None = Field(default=None, max_length=32)
    preferred_language: str | None = Field(default=None, max_length=16)
    guardian_email: EmailStr | None = None
    is_active: bool | None = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    grade_level: str
    preferred_language: str
    guardian_email: str | None
    consent_verified: bool
    is_active: bool


class ConsentIn(BaseModel):
    consent_type: Literal[
        "guardian_data_processing", "assistive_technology", "ai_processing", "media_capture"
    ]
    granted: bool
    granted_by: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("granted_by")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if v else v
