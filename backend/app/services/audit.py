"""Audit trail helper - every privileged mutation writes one row."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.identity import AuditLog


def record(
    db: Session,
    *,
    action: str,
    school_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    actor_email: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    request: Request | None = None,
) -> AuditLog:
    entry = AuditLog(
        school_id=school_id,
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id else None,
        metadata_=metadata or {},
        ip_address=(request.client.host if request and request.client else None),
        user_agent=(request.headers.get("user-agent")[:400] if request else None),
    )
    db.add(entry)
    db.flush()
    return entry


def list_for_school(db: Session, school_id: uuid.UUID, *, limit: int = 100, offset: int = 0) -> list[AuditLog]:
    return list(
        db.query(AuditLog)
        .filter(AuditLog.school_id == school_id)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
