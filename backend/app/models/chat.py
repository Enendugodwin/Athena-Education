"""Teacher↔class and teacher↔learner messaging.

Deliberate safety boundary: a learner can only reach their own teachers. There is
no learner-to-learner channel, and any room with a learner in it always has a
teacher in it, because a room cannot exist without one.
"""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import SchoolScopedMixin, TimestampMixin, new_uuid

RoomKind = Literal["class", "direct"]


class ChatRoom(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "chat_rooms"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)

    # kind='class': the whole class, teacher(s) + enrolled learners.
    class_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("classes.id", ondelete="CASCADE"), index=True
    )
    teacher_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    # kind='direct': exactly one teacher and one learner.
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), index=True
    )

    is_archived: Mapped[bool] = mapped_column(nullable=False, default=False)
    last_message_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("kind IN ('class', 'direct')", name="ck_chat_room_kind"),
        CheckConstraint(
            "(kind = 'class' AND class_id IS NOT NULL) OR (kind = 'direct' AND student_id IS NOT NULL)",
            name="ck_chat_room_target",
        ),
        UniqueConstraint("class_id", name="uq_chat_room_class"),
        UniqueConstraint("teacher_id", "student_id", name="uq_chat_room_direct"),
        Index("ix_chat_rooms_school_kind", "school_id", "kind"),
    )


class ChatMessage(Base, TimestampMixin, SchoolScopedMixin):
    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chat_rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_role: Mapped[str] = mapped_column(String(24), nullable=False, default="student")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    # {language_code: {body, provider, model, degraded}}. The original body is never
    # overwritten, so a machine translation can always be checked or discarded.
    translations: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    # Moderation trail: nothing is hard-deleted, so a safeguarding concern is
    # still reviewable after the fact.
    deleted_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint("char_length(body) > 0 AND char_length(body) <= 2000", name="ck_chat_body_length"),
        Index("ix_chat_messages_room_created", "room_id", "created_at"),
    )


__all__ = ["ChatRoom", "ChatMessage"]
