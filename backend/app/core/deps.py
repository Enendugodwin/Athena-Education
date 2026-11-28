"""FastAPI dependencies: database session, authentication and authorisation."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db_session
from app.core.errors import Forbidden, Unauthorized
from app.models.base import UserRole
from app.models.identity import SchoolMember, User


@dataclass(frozen=True)
class Principal:
    user: User
    school_id: uuid.UUID | None
    role: str
    is_platform_admin: bool

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id

    @property
    def school_id_required(self) -> uuid.UUID:
        if self.school_id is None:
            raise Forbidden("This action requires a school context")
        return self.school_id


def get_db(request: Request) -> Iterator[Session]:
    principal = getattr(request.state, "principal", None) or {}
    generator = get_db_session(
        school_id=principal.get("school_id"),
        user_id=principal.get("user_id"),
        is_platform_admin=(principal.get("role") == UserRole.PLATFORM_ADMIN),
    )
    yield from generator


DbSession = Annotated[Session, Depends(get_db)]


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise Unauthorized("Missing bearer token")
    return header[7:].strip()


def get_principal(request: Request, db: DbSession) -> Principal:
    state_principal = getattr(request.state, "principal", None)
    if not state_principal:
        raise Unauthorized("Authentication required")

    user = db.get(User, uuid.UUID(str(state_principal["user_id"])))
    if user is None or not user.is_active:
        raise Unauthorized("Account is not active")

    school_id = state_principal.get("school_id")
    school_uuid: uuid.UUID | None = uuid.UUID(str(school_id)) if school_id else None

    if user.role == UserRole.PLATFORM_ADMIN:
        return Principal(user=user, school_id=None, role=user.role, is_platform_admin=True)

    if school_uuid is None:
        raise Unauthorized("Token has no school context")
    if str(user.role) != str(state_principal.get("role")):
        raise Unauthorized("Token role no longer matches the account")

    membership = db.scalar(
        select(SchoolMember).where(
            SchoolMember.school_id == school_uuid, SchoolMember.user_id == user.id
        )
    )
    if membership is None or membership.status != "active":
        raise Forbidden("You are not an active member of this school")

    return Principal(
        user=user, school_id=school_uuid, role=membership.role, is_platform_admin=False
    )


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def require_roles(*roles: str):
    allowed = {str(r) for r in roles}

    def _dependency(principal: CurrentPrincipal) -> Principal:
        if principal.is_platform_admin:
            return principal
        if str(principal.role) not in allowed:
            raise Forbidden("You do not have permission to perform this action")
        return principal

    return _dependency


TeacherOrAdmin = Annotated[
    Principal, Depends(require_roles(UserRole.TEACHER, UserRole.SCHOOL_ADMIN))
]
AdminOnly = Annotated[Principal, Depends(require_roles(UserRole.SCHOOL_ADMIN))]
StudentOnly = Annotated[Principal, Depends(require_roles(UserRole.STUDENT))]
AnyStaff = Annotated[
    Principal, Depends(require_roles(UserRole.TEACHER, UserRole.SCHOOL_ADMIN, UserRole.STUDENT))
]
PlatformAdmin = Annotated[Principal, Depends(require_roles(UserRole.PLATFORM_ADMIN))]
SchoolMemberAny = Annotated[
    Principal, Depends(require_roles(UserRole.SCHOOL_ADMIN, UserRole.TEACHER, UserRole.STUDENT))
]
