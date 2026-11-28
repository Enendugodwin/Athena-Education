"""Chat auto-translation.

A teacher writes in English; a learner whose profile is set to Yorùbá reads it in
Yorùbá. Design rules:

* the sender's text is never overwritten - translations live beside it, keyed by
  language, so the original is always recoverable;
* the recipient is told the message was translated, and can reveal the original
  in one tap;
* translation is asynchronous, so sending a message is never blocked by a model;
* only languages the room actually needs are translated, capped, to keep cost and
  latency bounded;
* if translation fails the original is shown and the failure is recorded - it is
  never replaced with invented text.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import UserRole
from app.models.chat import ChatMessage, ChatRoom
from app.models.identity import ClassEnrollment, SchoolClass, SchoolMember, Student, User
from app.models.language import Language

logger = logging.getLogger("athena.chat")

MAX_TARGET_LANGUAGES = 3


def room_languages(db: Session, *, room: ChatRoom, sender_id: uuid.UUID | None = None) -> list[str]:
    """Distinct preferred languages of the people in the room, as text.

    Priority is given to teacher languages on the assumption that the teacher is
    the one who must be understood, then learners are added in enrolment order.
    """
    languages: list[str] = []

    if room.kind == "class" and room.class_id:
        klass = db.get(SchoolClass, room.class_id)
        teacher_ids = [room.teacher_id] if room.teacher_id else []
        if klass is not None and klass.teacher_id and klass.teacher_id not in teacher_ids:
            teacher_ids.append(klass.teacher_id)
        for teacher_id in teacher_ids:
            user = db.get(User, teacher_id)
            if user and user.preferred_language:
                languages.append(user.preferred_language)

        student_ids = [
            row[0]
            for row in db.execute(
                select(Student.id).join(
                    ClassEnrollment, ClassEnrollment.student_id == Student.id
                ).where(
                    ClassEnrollment.class_id == room.class_id,
                    ClassEnrollment.status == "active",
                )
            ).all()
        ]
    elif room.student_id:
        student_ids = [room.student_id]
    else:
        student_ids = []

    if room.teacher_id and room.kind == "direct":
        user = db.get(User, room.teacher_id)
        if user and user.preferred_language:
            languages.insert(0, user.preferred_language)

    if student_ids:
        rows = db.execute(
            select(User.preferred_language)
            .join(Student, Student.user_id == User.id)
            .where(Student.id.in_(student_ids))
            .order_by(Student.display_name)
        ).all()
        languages.extend(row[0] for row in rows if row[0])

    if sender_id:
        sender = db.get(User, sender_id)
        if sender and sender.preferred_language:
            languages.insert(0, sender.preferred_language)

    seen: list[str] = []
    for code in languages:
        if code and code not in seen:
            seen.append(code)
    return seen


def target_languages(db: Session, *, room: ChatRoom, message: ChatMessage, limit: int = MAX_TARGET_LANGUAGES) -> list[str]:
    """Languages this message still needs, excluding its own and unknown ones."""
    candidates = [
        code
        for code in room_languages(db, room=room, sender_id=message.sender_id)
        if code != message.language_code
    ]
    known = {
        row[0] for row in db.execute(select(Language.code).where(Language.code.in_(candidates))).all()
    }
    already = set((message.translations or {}).keys())
    ordered = [code for code in candidates if code in known and code not in already]
    return ordered[:limit]


def translate_message(db: Session, *, message: ChatMessage, room: ChatRoom, actor_id: uuid.UUID | None = None) -> dict:
    """Translate one message into the languages the room needs."""
    from app.ai.orchestrator import Orchestrator

    targets = target_languages(db, room=room, message=message)
    if not targets:
        return {"translated": 0, "languages": []}

    orchestrator = Orchestrator(db)
    for code in targets:
        try:
            outcome = orchestrator.translate(
                payload={
                    "source_language": message.language_code,
                    "target_language": code,
                    "target_name": code,
                    "glossary": {},
                    "segments": [{"key": "body", "text": message.body}],
                },
                school_id=message.school_id,
                user_id=actor_id or message.sender_id,
                entity_type="chat_message",
                entity_id=str(message.id),
            )
            segments = outcome.data.get("segments") or []
            translated = next(
                (s.get("text") for s in segments if s.get("key") == "body"),
                segments[0].get("text") if segments else None,
            )
            if not translated:
                continue

            # Two honesty guards. Chat has no human review step, so:
            #  1. a provider that is not a model (the offline glossary engine) must
            #     never be presented to a learner as a translation;
            #  2. if the "translation" is byte-identical to the original, nothing
            #     was translated and claiming otherwise is a lie.
            if not outcome.is_model_output:
                logger.info("skipping chat translation into %s: no model provider configured", code)
                continue
            if " ".join(str(translated).split()).casefold() == " ".join(message.body.split()).casefold():
                logger.info("skipping chat translation into %s: provider returned the source text", code)
                continue

            message.translations = {
                **(message.translations or {}),
                code: {
                    "body": str(translated)[:4000],
                    "provider": outcome.provider,
                    "model": outcome.model,
                    "degraded": outcome.degraded,
                },
            }
        except Exception as exc:  # noqa: BLE001 - a failed translation must not break chat
            logger.warning("chat translation to %s failed: %s", code, exc)

    db.flush()
    return {"translated": len(message.translations or {}), "languages": targets}


def resolve(db: Session, *, message: ChatMessage, language: str, room: ChatRoom | None = None) -> dict:
    """Pick the body to show, and say whether it was translated."""
    translations = message.translations or {}
    entry = translations.get(language)

    if not entry and room is not None and message.deleted_at is None:
        # A language added to the room after the message was sent: translate on
        # read rather than leaving that learner with a foreign language.
        if language != message.language_code and target_languages(
            db, room=room, message=message, limit=MAX_TARGET_LANGUAGES
        ):
            translate_message(db, message=message, room=room)
            entry = (message.translations or {}).get(language)

    if message.deleted_at is not None:
        return {"body": "[message removed]", "translated": False, "original_body": None}

    if entry and language != message.language_code:
        return {
            "body": entry.get("body", message.body),
            "translated": True,
            "original_body": message.body,
            "translated_by": entry.get("provider"),
            "degraded": bool(entry.get("degraded")),
        }
    return {"body": message.body, "translated": False, "original_body": None}


def needs_translation(db: Session, *, room: ChatRoom, message: ChatMessage) -> bool:
    return bool(target_languages(db, room=room, message=message))
