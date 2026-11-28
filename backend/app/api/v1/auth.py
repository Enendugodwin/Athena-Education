"""Authentication: school onboarding, login, token refresh and identity."""

from __future__ import annotations

import re
import uuid
from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.db import set_tenant_context
from app.core.deps import CurrentPrincipal, DbSession
from app.core.errors import Conflict, Unauthorized, ValidationFailed
from app.core.security import (
    create_token,
    decode_token,
    hash_opaque_token,
    hash_password,
    new_opaque_token,
    utcnow,
    verify_password,
    TokenError,
)
from app.models.base import ConsentType, UserRole
from app.models.identity import ConsentRecord, RefreshToken, School, SchoolMember, Student, User
from app.models.learning import AccessibilityProfile
from app.schemas.org import LoginRequest, RefreshRequest, RegisterSchoolRequest, TokenPair
from app.services import audit
from app.services.serializers import membership_out, school_out, user_out

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:48] or "school"
    return base


def _unique_slug(db, value: str) -> str:
    base = _slugify(value)
    candidate = base
    counter = 1
    while db.scalar(select(School.id).where(School.slug == candidate)):
        counter += 1
        candidate = f"{base}-{counter}"
    return candidate


def _issue_tokens(db, user: User, school_id: uuid.UUID | None, role: str, request: Request) -> TokenPair:
    access = create_token(user_id=str(user.id), school_id=str(school_id) if school_id else None, role=role)
    refresh_raw = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_opaque_token(refresh_raw),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
            user_agent=(request.headers.get("user-agent") or "")[:400],
        )
    )
    db.flush()
    return TokenPair(
        access_token=access,
        refresh_token=refresh_raw,
        expires_in=settings.access_token_minutes * 60,
    )


@router.post("/register-school", status_code=status.HTTP_201_CREATED)
def register_school(payload: RegisterSchoolRequest, request: Request, db: DbSession) -> dict:
    """Create a school and its first administrator.

    In production this endpoint should be restricted (invite-only or behind a
    verified domain); it is open here so a new deployment can be onboarded.
    """
    if db.scalar(select(User).where(User.email == payload.admin_email.lower())):
        raise Conflict("An account with this email already exists")

    school = School(
        name=payload.school_name.strip(),
        slug=_unique_slug(db, payload.school_name),
        country=payload.country,
        timezone=payload.timezone,
        default_language=payload.default_language,
        contact_email=str(payload.admin_email),
    )
    db.add(school)
    db.flush()

    user = User(
        email=str(payload.admin_email).lower(),
        hashed_password=hash_password(payload.admin_password),
        full_name=payload.admin_full_name.strip(),
        role=UserRole.SCHOOL_ADMIN.value,
        preferred_language=payload.default_language,
        is_verified=True,
    )
    db.add(user)
    db.flush()

    set_tenant_context(db, school_id=str(school.id), user_id=str(user.id))
    db.add(SchoolMember(school_id=school.id, user_id=user.id, role=UserRole.SCHOOL_ADMIN.value, title="Administrator"))
    db.flush()

    audit.record(
        db,
        action="school.registered",
        school_id=school.id,
        actor_id=user.id,
        actor_email=user.email,
        entity_type="school",
        entity_id=str(school.id),
        request=request,
    )

    tokens = _issue_tokens(db, user, school.id, user.role, request)
    return {
        "school": school_out(school),
        "user": user_out(user),
        "tokens": tokens.model_dump(),
        "school_id": str(school.id),
        "role": user.role,
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: DbSession) -> dict:
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user is None or not verify_password(payload.password, user.hashed_password):
        # Same message and status for unknown user and wrong password.
        raise Unauthorized("Email or password is incorrect")
    if not user.is_active:
        raise Unauthorized("This account has been deactivated")

    set_tenant_context(db, school_id=None, user_id=str(user.id))
    memberships = list(
        db.scalars(
            select(SchoolMember).where(
                SchoolMember.user_id == user.id, SchoolMember.status == "active"
            )
        ).all()
    )

    if user.role != UserRole.PLATFORM_ADMIN.value and not memberships:
        raise Unauthorized("This account is not attached to an active school")

    chosen: SchoolMember | None = None
    if payload.school_id:
        chosen = next((m for m in memberships if m.school_id == payload.school_id), None)
        if chosen is None:
            raise Unauthorized("You do not have access to that school")
    else:
        chosen = memberships[0] if memberships else None

    school_id = chosen.school_id if chosen else None
    role = chosen.role if chosen else user.role

    set_tenant_context(db, school_id=str(school_id) if school_id else None, user_id=str(user.id))
    tokens = _issue_tokens(db, user, school_id, role, request)
    user.last_login_at = utcnow()
    db.flush()

    schools = []
    for member in memberships:
        school = db.get(School, member.school_id)
        if school:
            schools.append(membership_out(member, school))

    audit.record(
        db,
        action="auth.login",
        school_id=school_id,
        actor_id=user.id,
        actor_email=user.email,
        request=request,
    )

    return {
        "user": user_out(user),
        "tokens": tokens.model_dump(),
        "memberships": schools,
        "school_id": str(school_id) if school_id else None,
        "role": role,
    }


@router.post("/refresh")
def refresh(payload: RefreshRequest, request: Request, db: DbSession) -> dict:
    token_hash = hash_opaque_token(payload.refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if record is None or record.revoked_at is not None or record.expires_at < utcnow():
        raise Unauthorized("Refresh token is invalid or has expired")

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Account is not active")

    set_tenant_context(db, school_id=None, user_id=str(user.id))
    member = db.scalar(
        select(SchoolMember).where(
            SchoolMember.user_id == user.id, SchoolMember.status == "active"
        )
    )
    school_id = member.school_id if member else None
    role = member.role if member else user.role
    set_tenant_context(db, school_id=str(school_id) if school_id else None, user_id=str(user.id))

    record.revoked_at = utcnow()
    tokens = _issue_tokens(db, user, school_id, role, request)
    return {"tokens": tokens.model_dump(), "school_id": str(school_id) if school_id else None, "role": role}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: RefreshRequest, db: DbSession) -> Response:
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_opaque_token(payload.refresh_token)))
    if record:
        record.revoked_at = utcnow()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
def me(principal: CurrentPrincipal, db: DbSession) -> dict:
    memberships = list(
        db.scalars(select(SchoolMember).where(SchoolMember.user_id == principal.user_id)).all()
    )
    schools = []
    for member in memberships:
        school = db.get(School, member.school_id)
        if school:
            schools.append(membership_out(member, school))

    student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
    profile = db.scalar(
        select(AccessibilityProfile).where(
            AccessibilityProfile.user_id == principal.user_id, AccessibilityProfile.is_default.is_(True)
        )
    )

    return {
        "user": user_out(principal.user),
        "memberships": schools,
        "active_school_id": str(principal.school_id) if principal.school_id else None,
        "role": principal.role,
        "is_platform_admin": principal.is_platform_admin,
        "student_id": str(student.id) if student else None,
        "accessibility_profile_id": str(profile.id) if profile else None,
    }


@router.post("/switch-school/{school_id}")
def switch_school(school_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DbSession) -> dict:
    """Issue a token scoped to a different school the user already belongs to."""
    member = db.scalar(
        select(SchoolMember).where(
            SchoolMember.school_id == school_id,
            SchoolMember.user_id == principal.user_id,
            SchoolMember.status == "active",
        )
    )
    if member is None:
        raise Unauthorized("You do not have access to that school")
    tokens = _issue_tokens(db, principal.user, school_id, member.role, request)
    return {"tokens": tokens.model_dump(), "school_id": str(school_id), "role": member.role}


@router.patch("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: dict, principal: CurrentPrincipal, db: DbSession) -> Response:
    current = str(payload.get("current_password") or "")
    new = str(payload.get("new_password") or "")
    if not verify_password(current, principal.user.hashed_password):
        raise Unauthorized("Current password is incorrect")
    if len(new) < settings.password_min_length:
        raise ValidationFailed(f"Password must be at least {settings.password_min_length} characters")
    principal.user.hashed_password = hash_password(new)
    db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/bootstrap-consent")
def consent_catalogue() -> dict:
    return {
        "consent_types": [
            {
                "key": ConsentType.GUARDIAN_DATA_PROCESSING.value,
                "label": "Guardian consent for data processing",
                "required_for": "Creating a learner account",
            },
            {
                "key": ConsentType.ASSISTIVE_TECHNOLOGY.value,
                "label": "Use of assistive technology",
                "required_for": "Nothing - accessibility needs no consent",
            },
            {
                "key": ConsentType.AI_PROCESSING.value,
                "label": "AI-assisted lesson generation",
                "required_for": "Sending lesson text to an external model provider",
            },
            {
                "key": ConsentType.MEDIA_CAPTURE.value,
                "label": "Audio/video capture",
                "required_for": "Student-recorded speech or video",
            },
        ]
    }
