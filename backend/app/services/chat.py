"""Chat rooms and message delivery.

Two room types only:

* ``class``  — one per class; the class teacher(s) and every enrolled learner.
* ``direct`` — exactly one teacher and one learner.

A learner can never open a room with another learner, and a room containing a
learner always has a teacher, because a room cannot be created without one.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.models.chat import ChatMessage, ChatRoom
from app.models.identity import ClassEnrollment, SchoolClass, Student, User
from app.models.base import UserRole


def _enrolled_class_ids(db: Session, student_id: uuid.UUID) -> list[uuid.UUID]:
    return [
        row[0]
        for row in db.execute(
            select(ClassEnrollment.class_id).where(
                ClassEnrollment.student_id == student_id, ClassEnrollment.status == "active"
            )
        ).all()
    ]


def room_for_class(db: Session, *, school_id: uuid.UUID, klass: SchoolClass, created_by: uuid.UUID) -> ChatRoom:
    room = db.scalar(select(ChatRoom).where(ChatRoom.class_id == klass.id))
    if room is not None:
        return room
    room = ChatRoom(
        school_id=school_id,
        kind="class",
        title=klass.name,
        class_id=klass.id,
        teacher_id=klass.teacher_id or created_by,
    )
    db.add(room)
    db.flush()
    return room


def room_for_direct(
    db: Session,
    *,
    school_id: uuid.UUID,
    teacher_id: uuid.UUID,
    student: Student,
    title: str | None = None,
) -> ChatRoom:
    room = db.scalar(
        select(ChatRoom).where(
            ChatRoom.teacher_id == teacher_id, ChatRoom.student_id == student.id
        )
    )
    if room is not None:
        return room
    room = ChatRoom(
        school_id=school_id,
        kind="direct",
        title=title or f"Teacher ↔ {student.display_name}",
        teacher_id=teacher_id,
        student_id=student.id,
    )
    db.add(room)
    db.flush()
    return room


def can_access(db: Session, *, room: ChatRoom, user: User, school_id: uuid.UUID) -> bool:
    if room.school_id != school_id:
        return False

    if user.role in {UserRole.SCHOOL_ADMIN.value, UserRole.PLATFORM_ADMIN.value}:
        return True

    if room.kind == "class":
        if user.role == UserRole.TEACHER.value:
            if room.teacher_id == user.id:
                return True
            klass = db.get(SchoolClass, room.class_id) if room.class_id else None
            return klass is not None and klass.teacher_id == user.id
        student = db.scalar(select(Student).where(Student.user_id == user.id))
        return student is not None and room.class_id in _enrolled_class_ids(db, student.id)

    # direct room
    if room.teacher_id == user.id:
        return True
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    return student is not None and room.student_id == student.id


def require_access(db: Session, *, room: ChatRoom, user: User, school_id: uuid.UUID) -> None:
    if not can_access(db, room=room, user=user, school_id=school_id):
        raise NotFound("Conversation not found")


def visible_rooms(db: Session, *, user: User, school_id: uuid.UUID) -> list[ChatRoom]:
    if user.role in {UserRole.SCHOOL_ADMIN.value, UserRole.PLATFORM_ADMIN.value}:
        rooms = list(
            db.scalars(
                select(ChatRoom)
                .where(ChatRoom.school_id == school_id, ChatRoom.is_archived.is_(False))
                .order_by(ChatRoom.last_message_at.desc().nullslast(), ChatRoom.title)
            ).all()
        )
        return rooms

    if user.role == UserRole.TEACHER.value:
        taught = select(SchoolClass.id).where(SchoolClass.teacher_id == user.id)
        rooms = list(
            db.scalars(
                select(ChatRoom)
                .where(
                    ChatRoom.school_id == school_id,
                    ChatRoom.is_archived.is_(False),
                    or_(
                        ChatRoom.teacher_id == user.id,
                        ChatRoom.class_id.in_(taught),
                    ),
                )
                .order_by(ChatRoom.last_message_at.desc().nullslast(), ChatRoom.title)
            ).all()
        )
        return rooms

    student = db.scalar(select(Student).where(Student.user_id == user.id))
    if student is None:
        return []
    class_ids = _enrolled_class_ids(db, student.id)
    rooms = list(
        db.scalars(
            select(ChatRoom)
            .where(
                ChatRoom.school_id == school_id,
                ChatRoom.is_archived.is_(False),
                or_(
                    ChatRoom.student_id == student.id,
                    ChatRoom.class_id.in_(class_ids) if class_ids else False,
                ),
            )
            .order_by(ChatRoom.last_message_at.desc().nullslast(), ChatRoom.title)
        ).all()
    )
    return rooms


def post_message(
    db: Session,
    *,
    room: ChatRoom,
    sender: User,
    body: str,
    language_code: str | None = None,
) -> ChatMessage:
    text = (body or "").strip()
    if not text:
        raise ValidationFailed("A message cannot be empty")
    if len(text) > 2000:
        raise ValidationFailed("Messages are limited to 2000 characters")

    message = ChatMessage(
        school_id=room.school_id,
        room_id=room.id,
        sender_id=sender.id,
        sender_role=sender.role,
        body=text,
        language_code=language_code or sender.preferred_language or "en",
    )
    db.add(message)
    room.last_message_at = datetime.now(UTC)
    db.flush()
    return message


def messages(
    db: Session,
    *,
    room: ChatRoom,
    after_id: uuid.UUID | None = None,
    limit: int = 50,
) -> list[ChatMessage]:
    query = select(ChatMessage).where(ChatMessage.room_id == room.id)
    if after_id is not None:
        cursor = db.get(ChatMessage, after_id)
        if cursor is not None:
            query = query.where(ChatMessage.created_at > cursor.created_at)
    rows = list(
        db.scalars(query.order_by(ChatMessage.created_at.asc()).limit(max(1, min(limit, 200)))).all()
    )
    return rows


def latest_summaries(db: Session, *, rooms: list[ChatRoom]) -> dict[uuid.UUID, dict]:
    if not rooms:
        return {}
    room_ids = [room.id for room in rooms]

    latest = {}
    for room_id, created_at in db.execute(
        select(ChatMessage.room_id, func.max(ChatMessage.created_at))
        .where(ChatMessage.room_id.in_(room_ids), ChatMessage.deleted_at.is_(None))
        .group_by(ChatMessage.room_id)
    ).all():
        latest[room_id] = created_at

    out: dict[uuid.UUID, dict] = {}
    for room_id, created_at in latest.items():
        message = db.scalar(
            select(ChatMessage)
            .where(ChatMessage.room_id == room_id, ChatMessage.created_at == created_at)
            .limit(1)
        )
        if message is None:
            continue
        sender = db.get(User, message.sender_id)
        out[room_id] = {
            "preview": message.body[:140],
            "sender_name": sender.full_name if sender else "Unknown",
            "at": created_at,
        }
    return out


def unread_count(db: Session, *, room: ChatRoom, user: User, since: datetime | None) -> int:
    query = select(func.count()).select_from(ChatMessage).where(
        ChatMessage.room_id == room.id,
        ChatMessage.deleted_at.is_(None),
        ChatMessage.sender_id != user.id,
    )
    if since is not None:
        query = query.where(ChatMessage.created_at > since)
    return int(db.scalar(query) or 0)
