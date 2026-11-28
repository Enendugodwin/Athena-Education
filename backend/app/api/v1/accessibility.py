"""Accessibility profiles, AAC boards and assistive capability reporting."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select

from app.ai.speech import tts_available
from app.core.deps import CurrentPrincipal, DbSession, TeacherOrAdmin
from app.core.errors import Conflict, NotFound
from app.models.identity import Student
from app.models.language import SignLanguageAsset
from app.models.learning import AacBoard, AccessibilityProfile
from app.models.lesson import LessonAsset
from app.schemas.platform import AacBoardIn, AccessibilityProfileIn
from app.services import audit
from app.services.serializers import aac_board_out, accessibility_out

router = APIRouter(tags=["accessibility"])

CORE_AAC_SYMBOLS = [
    {"label": "I", "say": "I", "symbol": "🙂", "category": "core", "color": "blue"},
    {"label": "want", "say": "I want", "symbol": "🤲", "category": "core", "color": "blue"},
    {"label": "help", "say": "I need help", "symbol": "🆘", "category": "core", "color": "red"},
    {"label": "more", "say": "more", "symbol": "➕", "category": "core", "color": "green"},
    {"label": "stop", "say": "stop", "symbol": "✋", "category": "core", "color": "red"},
    {"label": "yes", "say": "yes", "symbol": "✅", "category": "core", "color": "green"},
    {"label": "no", "say": "no", "symbol": "❌", "category": "core", "color": "red"},
    {"label": "finished", "say": "I am finished", "symbol": "🏁", "category": "core", "color": "green"},
    {"label": "again", "say": "again please", "symbol": "🔁", "category": "core", "color": "blue"},
    {"label": "question", "say": "I have a question", "symbol": "❓", "category": "school", "color": "amber"},
    {"label": "understand", "say": "I understand", "symbol": "💡", "category": "school", "color": "green"},
    {"label": "confused", "say": "I do not understand", "symbol": "🤔", "category": "school", "color": "amber"},
    {"label": "read", "say": "please read it to me", "symbol": "📖", "category": "school", "color": "blue"},
    {"label": "slow", "say": "please go slower", "symbol": "🐢", "category": "school", "color": "amber"},
    {"label": "break", "say": "I need a break", "symbol": "☕", "category": "needs", "color": "amber"},
    {"label": "water", "say": "I want water", "symbol": "💧", "category": "needs", "color": "blue"},
]


def _default_profile(db, principal) -> AccessibilityProfile:
    profile = db.scalar(
        select(AccessibilityProfile).where(
            AccessibilityProfile.user_id == principal.user_id,
            AccessibilityProfile.is_default.is_(True),
        )
    )
    if profile is None:
        student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
        profile = AccessibilityProfile(
            school_id=principal.school_id_required,
            user_id=principal.user_id,
            student_id=student.id if student else None,
            display_name="My settings",
            is_default=True,
            language_code=principal.user.preferred_language or "en",
        )
        db.add(profile)
        db.flush()
    return profile


@router.get("/me/accessibility")
def get_my_accessibility(principal: CurrentPrincipal, db: DbSession) -> dict:
    return accessibility_out(_default_profile(db, principal))


@router.put("/me/accessibility")
def update_my_accessibility(payload: AccessibilityProfileIn, principal: CurrentPrincipal, db: DbSession) -> dict:
    profile = _default_profile(db, principal)
    data = payload.model_dump()
    for field, value in data.items():
        if field == "display_name":
            continue
        setattr(profile, field, value)
    if payload.display_name:
        profile.display_name = payload.display_name

    if payload.aac_board_id:
        board = db.get(AacBoard, payload.aac_board_id)
        if board is None or board.school_id != principal.school_id_required:
            raise NotFound("AAC board not found")

    if payload.language_code and payload.language_code != principal.user.preferred_language:
        principal.user.preferred_language = payload.language_code
    db.flush()
    return accessibility_out(profile)


@router.get("/me/accessibility/profiles")
def list_profiles(principal: CurrentPrincipal, db: DbSession) -> list[dict]:
    rows = db.scalars(
        select(AccessibilityProfile)
        .where(AccessibilityProfile.user_id == principal.user_id)
        .order_by(AccessibilityProfile.created_at)
    ).all()
    if not rows:
        _default_profile(db, principal)
        rows = db.scalars(
            select(AccessibilityProfile).where(AccessibilityProfile.user_id == principal.user_id)
        ).all()
    return [accessibility_out(p) for p in rows]


@router.post("/me/accessibility/profiles", status_code=status.HTTP_201_CREATED)
def create_profile(payload: AccessibilityProfileIn, principal: CurrentPrincipal, db: DbSession) -> dict:
    student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
    profile = AccessibilityProfile(
        school_id=principal.school_id_required,
        user_id=principal.user_id,
        student_id=student.id if student else None,
        is_default=False,
        **payload.model_dump(),
    )
    db.add(profile)
    db.flush()
    return accessibility_out(profile)


@router.post("/me/accessibility/profiles/{profile_id}/activate")
def activate_profile(profile_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    profile = db.get(AccessibilityProfile, profile_id)
    if profile is None or profile.user_id != principal.user_id:
        raise NotFound("Profile not found")
    db.query(AccessibilityProfile).filter(
        AccessibilityProfile.user_id == principal.user_id
    ).update({"is_default": False})
    profile.is_default = True
    db.flush()
    return accessibility_out(profile)


@router.delete("/me/accessibility/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> None:
    profile = db.get(AccessibilityProfile, profile_id)
    if profile is None or profile.user_id != principal.user_id:
        raise NotFound("Profile not found")
    if profile.is_default:
        raise Conflict("The active profile cannot be deleted")
    db.delete(profile)


@router.get("/accessibility/capabilities")
def accessibility_capabilities(principal: CurrentPrincipal, db: DbSession) -> dict:
    """Report what is genuinely available in this deployment."""
    captions = db.scalar(
        select(LessonAsset).where(
            LessonAsset.school_id == principal.school_id_required,
            LessonAsset.kind == "captions",
        )
    )
    audio = db.scalar(
        select(LessonAsset).where(
            LessonAsset.school_id == principal.school_id_required, LessonAsset.kind == "audio"
        )
    )
    sign = db.scalar(
        select(SignLanguageAsset).where(SignLanguageAsset.status == "verified")
    )
    return {
        "server_text_to_speech": tts_available(),
        "browser_speech_synthesis": "available in every modern browser; no server call",
        "captions_available": captions is not None,
        "audio_lessons_available": audio is not None,
        "verified_sign_language_assets": 1 if sign else 0,
        "sign_language_note": (
            "Sign-language video is only published when a qualified reviewer verifies it. "
            "ATHENA never presents generated motion as sign language."
        ),
        "aac_boards_available": True,
        "keyboard_only_mode": True,
        "screen_reader_target": "WCAG 2.2 AA, tested with keyboard and screen-reader markup",
    }


# ------------------------------------------------------------------ AAC boards
@router.get("/aac-boards")
def list_boards(
    principal: CurrentPrincipal,
    db: DbSession,
    student_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[dict]:
    query = select(AacBoard).where(AacBoard.school_id == principal.school_id_required)
    if student_id:
        query = query.where(AacBoard.owner_student_id == student_id)
    rows = db.scalars(query.order_by(AacBoard.created_at)).all()
    return [aac_board_out(b) for b in rows]


@router.post("/aac-boards", status_code=status.HTTP_201_CREATED)
def create_board(payload: AacBoardIn, principal: TeacherOrAdmin, db: DbSession) -> dict:
    if payload.owner_student_id:
        student = db.get(Student, payload.owner_student_id)
        if student is None or student.school_id != principal.school_id_required:
            raise NotFound("Student not found")
    board = AacBoard(
        school_id=principal.school_id_required,
        name=payload.name,
        language_code=payload.language_code,
        owner_student_id=payload.owner_student_id,
        is_shared=payload.is_shared,
        grid_columns=payload.grid_columns,
        symbols=[s.model_dump() for s in payload.symbols] or CORE_AAC_SYMBOLS,
        created_by=principal.user_id,
    )
    db.add(board)
    db.flush()
    audit.record(
        db,
        action="aac_board.created",
        school_id=board.school_id,
        actor_id=principal.user_id,
        entity_type="aac_board",
        entity_id=str(board.id),
    )
    return aac_board_out(board)


@router.post("/aac-boards/template", status_code=status.HTTP_201_CREATED)
def create_template_board(principal: CurrentPrincipal, db: DbSession) -> dict:
    """Every learner can start from a usable core-word board in one click."""
    board = AacBoard(
        school_id=principal.school_id_required,
        name=f"{principal.user.full_name.split()[0]}'s core board",
        language_code=principal.user.preferred_language or "en",
        is_shared=False,
        grid_columns=4,
        symbols=CORE_AAC_SYMBOLS,
        created_by=principal.user_id,
    )
    db.add(board)
    db.flush()
    profile = _default_profile(db, principal)
    profile.aac_enabled = True
    profile.aac_board_id = board.id
    db.flush()
    return aac_board_out(board)


@router.get("/aac-boards/{board_id}")
def get_board(board_id: uuid.UUID, principal: CurrentPrincipal, db: DbSession) -> dict:
    board = db.get(AacBoard, board_id)
    if board is None or board.school_id != principal.school_id_required:
        raise NotFound("Board not found")
    return aac_board_out(board)


@router.patch("/aac-boards/{board_id}")
def update_board(board_id: uuid.UUID, payload: AacBoardIn, principal: CurrentPrincipal, db: DbSession) -> dict:
    board = db.get(AacBoard, board_id)
    if board is None or board.school_id != principal.school_id_required:
        raise NotFound("Board not found")
    if board.owner_student_id:
        student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
        if principal.role != "school_admin" and principal.role != "teacher" and (
            student is None or board.owner_student_id != student.id
        ):
            raise NotFound("Board not found")
    board.name = payload.name
    board.language_code = payload.language_code
    board.grid_columns = payload.grid_columns
    board.symbols = [s.model_dump() for s in payload.symbols]
    db.flush()
    return aac_board_out(board)
