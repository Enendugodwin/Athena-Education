"""Messaging endpoints: class rooms and teacher↔learner direct rooms."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import CurrentPrincipal, DbSession, TeacherOrAdmin
from app.core.errors import Forbidden, NotFound
from app.core.security import utcnow
from app.models.base import UserRole
from app.models.chat import ChatMessage, ChatRoom
from app.models.identity import ClassEnrollment, SchoolClass, Student, User
from app.services import audit, chat, chat_translation, jobs

router = APIRouter(tags=["chat"])


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    language_code: str | None = Field(default=None, max_length=16)


class DirectRoomIn(BaseModel):
    student_id: uuid.UUID
    title: str | None = Field(default=None, max_length=160)


def _iso(value):
    return value.isoformat() if value else None


def _sender_name(db: DbSession, user_id: uuid.UUID) -> str:
    user = db.get(User, user_id)
    return user.full_name if user else "Unknown"


def _room_payload(db: DbSession, room: ChatRoom, *, user: User, summary: dict | None = None) -> dict:
    klass = db.get(SchoolClass, room.class_id) if room.class_id else None
    student = db.get(Student, room.student_id) if room.student_id else None
    teacher = db.get(User, room.teacher_id) if room.teacher_id else None
    return {
        "id": str(room.id),
        "kind": room.kind,
        "title": room.title,
        "class_id": str(room.class_id) if room.class_id else None,
        "class_name": klass.name if klass else None,
        "teacher_id": str(room.teacher_id) if room.teacher_id else None,
        "teacher_name": teacher.full_name if teacher else None,
        "student_id": str(room.student_id) if room.student_id else None,
        "student_name": student.display_name if student else None,
        "last_message": summary,
        "last_message_at": _iso(room.last_message_at),
        "is_archived": room.is_archived,
    }


def _message_payload(
    db: DbSession,
    message: ChatMessage,
    *,
    language: str | None = None,
    room: ChatRoom | None = None,
) -> dict:
    """Serialise a message in the reader's language.

    ``body`` is what the client renders. When it was machine-translated the payload
    also carries ``original_body``, so a reader can reveal the sender's own words.
    Nothing is ever presented as the original when it is a translation.
    """
    if language is None:
        resolved = {
            "body": message.body if message.deleted_at is None else "[message removed]",
            "translated": False,
            "original_body": None,
        }
    else:
        resolved = chat_translation.resolve(db, message=message, language=language, room=room)

    return {
        "id": str(message.id),
        "room_id": str(message.room_id),
        "sender_id": str(message.sender_id),
        "sender_name": _sender_name(db, message.sender_id),
        "sender_role": message.sender_role,
        "body": resolved["body"],
        "translated": resolved["translated"],
        "original_body": resolved.get("original_body"),
        "source_language": message.language_code,
        "available_languages": sorted((message.translations or {}).keys()),
        "language_code": language or message.language_code,
        "deleted": message.deleted_at is not None,
        "created_at": _iso(message.created_at),
    }


def _get_room(db: DbSession, room_id: uuid.UUID, principal) -> ChatRoom:
    room = db.get(ChatRoom, room_id)
    if room is None or room.school_id != principal.school_id_required:
        raise NotFound("Conversation not found")
    chat.require_access(db, room=room, user=principal.user, school_id=principal.school_id_required)
    return room


@router.get("/chat/rooms")
def list_rooms(principal: CurrentPrincipal, db: DbSession) -> list[dict]:
    rooms = chat.visible_rooms(db, user=principal.user, school_id=principal.school_id_required)
    summaries = chat.latest_summaries(db, rooms=rooms)
    return [
        {
            **_room_payload(db, room, user=principal.user, summary=summaries.get(room.id)),
            "message_count": db.scalar(
                select(ChatMessage.id)
                .where(ChatMessage.room_id == room.id, ChatMessage.deleted_at.is_(None))
                .limit(1)
            )
            is not None,
        }
        for room in rooms
    ]


@router.post("/chat/rooms/class/{class_id}", status_code=status.HTTP_201_CREATED)
def open_class_room(class_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> dict:
    klass = db.get(SchoolClass, class_id)
    if klass is None or klass.school_id != principal.school_id_required:
        raise NotFound("Class not found")
    room = chat.room_for_class(
        db, school_id=principal.school_id_required, klass=klass, created_by=principal.user_id
    )
    return _room_payload(db, room, user=principal.user)


@router.post("/chat/rooms/direct", status_code=status.HTTP_201_CREATED)
def open_direct_room(payload: DirectRoomIn, request: Request, principal: TeacherOrAdmin, db: DbSession) -> dict:
    """A teacher opens (or reopens) a conversation with one of their learners."""
    student = db.get(Student, payload.student_id)
    if student is None or student.school_id != principal.school_id_required:
        raise NotFound("Learner not found")

    if principal.role == UserRole.TEACHER.value:
        # A teacher may only message learners they actually teach.
        taught = select(SchoolClass.id).where(SchoolClass.teacher_id == principal.user_id)
        enrolled = db.scalar(
            select(ClassEnrollment.id).where(
                ClassEnrollment.student_id == student.id, ClassEnrollment.class_id.in_(taught)
            )
        )
        if enrolled is None:
            raise Forbidden("You can only message learners in your own classes")

    room = chat.room_for_direct(
        db,
        school_id=principal.school_id_required,
        teacher_id=principal.user_id,
        student=student,
        title=payload.title,
    )
    audit.record(
        db,
        action="chat.direct_room_opened",
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        entity_type="chat_room",
        entity_id=str(room.id),
        request=request,
    )
    return _room_payload(db, room, user=principal.user)


@router.get("/chat/rooms/{room_id}/messages")
def list_messages(
    room_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DbSession,
    after: Annotated[uuid.UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    language: Annotated[str | None, Query(max_length=16)] = None,
) -> dict:
    room = _get_room(db, room_id, principal)
    rows = chat.messages(db, room=room, after_id=after, limit=limit)
    reader_language = language or principal.user.preferred_language or "en"
    return {
        "room_id": str(room.id),
        "language": reader_language,
        "messages": [_message_payload(db, m, language=reader_language, room=room) for m in rows],
        "cursor": str(rows[-1].id) if rows else (str(after) if after else None),
    }


@router.post("/chat/rooms/{room_id}/messages", status_code=status.HTTP_201_CREATED)
def send_message(
    room_id: uuid.UUID,
    payload: MessageIn,
    background: BackgroundTasks,
    principal: CurrentPrincipal,
    db: DbSession,
) -> dict:
    room = _get_room(db, room_id, principal)
    if room.is_archived:
        raise Forbidden("This conversation is archived")
    message = chat.post_message(
        db,
        room=room,
        sender=principal.user,
        body=payload.body,
        language_code=payload.language_code,
    )
    # Translating must never delay a message: hand it to the worker and let the
    # reader's poll pick the translation up.
    if chat_translation.needs_translation(db, room=room, message=message):
        job = jobs.submit(
            db,
            kind="chat_translation",
            payload={"message_id": str(message.id)},
            school_id=room.school_id,
            user_id=principal.user_id,
            entity_type="chat_message",
            entity_id=str(message.id),
            dispatch_now=False,
        )
        jobs.enqueue(background, job)

    return _message_payload(db, message, language=principal.user.preferred_language)


@router.delete("/chat/messages/{message_id}", status_code=status.HTTP_200_OK)
def moderate_message(message_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DbSession) -> dict:
    """Soft-remove a message.

    Staff can remove anything in their school; a learner can remove their own
    message within 15 minutes. The row is retained for safeguarding review.
    """
    message = db.get(ChatMessage, message_id)
    if message is None or message.school_id != principal.school_id_required:
        raise NotFound("Message not found")

    is_self = message.sender_id == principal.user_id
    is_staff = principal.role in {
        UserRole.TEACHER.value,
        UserRole.SCHOOL_ADMIN.value,
        UserRole.PLATFORM_ADMIN.value,
    }
    if not is_staff:
        if not is_self:
            raise Forbidden("You can only remove your own messages")
        age = (utcnow() - message.created_at).total_seconds()
        if age > 15 * 60:
            raise Forbidden("Messages can only be removed within 15 minutes")

    message.deleted_at = utcnow()
    message.deleted_by = principal.user_id
    db.flush()
    audit.record(
        db,
        action="chat.message_removed",
        school_id=message.school_id,
        actor_id=principal.user_id,
        entity_type="chat_message",
        entity_id=str(message.id),
        metadata={"moderated": not is_self},
        request=request,
    )
    return {"id": str(message.id), "deleted": True}


@router.get("/chat/rooms/{room_id}")
def get_room(room_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    room = _get_room(db, room_id, principal)
    summary = chat.latest_summaries(db, rooms=[room]).get(room.id)
    return _room_payload(db, room, user=principal.user, summary=summary)


@router.get("/chat/languages")
def chat_languages(
    principal: CurrentPrincipal,
    db: DbSession,
    room_id: Annotated[uuid.UUID | None, Query()] = None,
) -> dict:
    """Languages this conversation can be read in."""
    reader = principal.user.preferred_language or "en"
    if room_id is None:
        return {"reader_language": reader, "languages": [reader]}
    room = _get_room(db, room_id, principal)
    return {"reader_language": reader, "languages": chat_translation.room_languages(db, room=room)}
