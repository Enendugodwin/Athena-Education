"""Job handlers: the bridge between the queue and the domain services."""

from __future__ import annotations

import re
import uuid
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.orchestrator import Orchestrator
from app.ai.speech import get_tts_provider
from app.core.errors import NotFound, ProviderUnavailable
from app.models.ai import AiJob
from app.models.base import AssetKind, LessonStatus, VariantStatus
from app.models.lesson import Lesson, LessonAsset, LessonTranslation, LessonVersion
from app.services import chat_translation, imaging, jobs, lessons, translations
from app.services.storage import get_storage

WORDS_PER_MINUTE = 150


def _lesson(db: Session, lesson_id: str) -> Lesson:
    lesson = db.get(Lesson, uuid.UUID(str(lesson_id)))
    if lesson is None:
        raise NotFound("Lesson not found")
    return lesson


def handle_lesson_generation(db: Session, job: AiJob) -> dict[str, Any]:
    payload = job.input or {}
    orchestrator = Orchestrator(db)
    outcome = orchestrator.generate_lesson(
        payload={
            "subject": payload.get("subject"),
            "topic": payload.get("topic"),
            "grade_level": payload.get("grade_level"),
            "curriculum": payload.get("curriculum") or "Not specified",
            "duration_minutes": payload.get("duration_minutes", 40),
            "difficulty": payload.get("difficulty", "standard"),
            "language": payload.get("language", "en"),
            "objectives": payload.get("objectives") or [],
        },
        school_id=job.school_id,
        user_id=job.created_by,
        entity_type="lesson",
        entity_id=job.entity_id,
        job=job,
        max_tokens=9000,
    )

    data = dict(outcome.data)
    data["duration_minutes"] = payload.get("duration_minutes", 40)
    data["difficulty"] = payload.get("difficulty", "standard")

    lesson = lessons.create_lesson(
        db,
        school_id=job.school_id,
        created_by=job.created_by,
        subject=payload.get("subject", "General"),
        topic=payload.get("topic", "Untitled"),
        grade_level=payload.get("grade_level", "6"),
        source_language=payload.get("language", "en"),
        curriculum=payload.get("curriculum"),
        origin="ai_generated",
        generation_meta={
            "provider": outcome.provider,
            "model": outcome.model,
            "degraded": outcome.degraded,
            "job_id": str(job.id),
            "is_model_output": outcome.is_model_output,
        },
        tags=payload.get("tags") or [],
        data=data,
    )

    assessment_items = (outcome.data.get("assessment") or {}).get("items") or []
    result: dict[str, Any] = {"lesson_id": str(lesson.id), "assessment_items": len(assessment_items)}
    if assessment_items:
        from app.services import assessments

        assessment = assessments.create_assessment(
            db,
            school_id=job.school_id,
            created_by=job.created_by,
            lesson=lesson,
            title=(outcome.data.get("assessment") or {}).get("title") or f"{lesson.topic} check",
            topic=lesson.topic,
            subject=lesson.subject,
            language_code=lesson.source_language,
            items=assessment_items,
            instructions=(outcome.data.get("assessment") or {}).get("instructions"),
        )
        result["assessment_id"] = str(assessment.id)

    requested = payload.get("auto_translate") or []
    if requested:
        translation_job = jobs.submit(
            db,
            kind="translation",
            payload={
                "lesson_id": str(lesson.id),
                "lesson_version_id": str(lesson.current_version_id),
                "languages": requested,
                "force": False,
            },
            school_id=job.school_id,
            user_id=job.created_by,
            entity_type="lesson",
            entity_id=str(lesson.id),
            # This handler *is* the worker: the follow-up must be dispatched here,
            # because no request-scoped background task will do it.
            dispatch_now=True,
        )
        result["translation_job_id"] = str(translation_job.id)

    # Every lesson gets real, labelled images for its diagram blocks. SVG needs no
    # provider, so this is cheap and deterministic; a hosted model is used instead
    # when the deployment configures one.
    diagram_job = jobs.submit(
        db,
        kind="diagram_generation",
        payload={
            "lesson_id": str(lesson.id),
            "lesson_version_id": str(lesson.current_version_id),
            "language": lesson.source_language,
        },
        school_id=job.school_id,
        user_id=job.created_by,
        entity_type="lesson",
        entity_id=str(lesson.id),
        dispatch_now=True,
    )
    result["diagram_job_id"] = str(diagram_job.id)

    return result


def handle_document_structuring(db: Session, job: AiJob) -> dict[str, Any]:
    payload = job.input or {}
    orchestrator = Orchestrator(db)
    outcome = orchestrator.structure_document(
        payload={
            "title": payload.get("title") or "Uploaded lesson",
            "language": payload.get("language", "en"),
            "grade_level": payload.get("grade_level", "6"),
            "document_text": payload.get("document_text", ""),
        },
        school_id=job.school_id,
        user_id=job.created_by,
        entity_type="lesson",
        job=job,
        max_tokens=9000,
    )

    data = dict(outcome.data)
    data["duration_minutes"] = payload.get("duration_minutes", 40)
    data["difficulty"] = payload.get("difficulty", "standard")

    lesson = lessons.create_lesson(
        db,
        school_id=job.school_id,
        created_by=job.created_by,
        subject=payload.get("subject", "General"),
        topic=payload.get("topic") or (payload.get("title") or "Uploaded lesson"),
        grade_level=payload.get("grade_level", "6"),
        source_language=payload.get("language", "en"),
        curriculum=payload.get("curriculum"),
        origin="teacher_upload",
        generation_meta={
            "provider": outcome.provider,
            "degraded": outcome.degraded,
            "job_id": str(job.id),
            "warnings": outcome.data.get("warnings", []),
            "injection_flags": payload.get("injection_flags", []),
        },
        data=data,
    )

    if payload.get("storage_key"):
        db.add(
            LessonAsset(
                school_id=lesson.school_id,
                lesson_id=lesson.id,
                lesson_version_id=lesson.current_version_id,
                kind=AssetKind.DOCUMENT.value,
                language_code=lesson.source_language,
                storage_key=payload["storage_key"],
                mime_type=payload.get("mime_type"),
                byte_size=payload.get("byte_size"),
                alt_text=payload.get("filename"),
                metadata_={
                    "original_filename": payload.get("filename"),
                    "extraction_warnings": payload.get("warnings", []),
                },
            )
        )

    # Uploaded material deserves the same treatment as generated lessons: a
    # labelled diagram where the structure allows it, plus a topic photograph.
    diagram_job = jobs.submit(
        db,
        kind="diagram_generation",
        payload={
            "lesson_id": str(lesson.id),
            "lesson_version_id": str(lesson.current_version_id),
            "language": lesson.source_language,
        },
        school_id=job.school_id,
        user_id=job.created_by,
        entity_type="lesson",
        entity_id=str(lesson.id),
        dispatch_now=True,
    )

    return {
        "lesson_id": str(lesson.id),
        "warnings": outcome.data.get("warnings", []),
        "injection_flags": payload.get("injection_flags", []),
        "diagram_job_id": str(diagram_job.id),
    }


def handle_translation(db: Session, job: AiJob) -> dict[str, Any]:
    payload = job.input or {}
    lesson = _lesson(db, payload.get("lesson_id"))
    version_id = payload.get("lesson_version_id") or lesson.current_version_id
    version = db.get(LessonVersion, uuid.UUID(str(version_id)))
    if version is None:
        raise NotFound("Lesson version not found")

    results = translations.translate_version(
        db,
        lesson=lesson,
        version=version,
        languages=payload.get("languages") or [],
        actor_id=job.created_by,
        force=bool(payload.get("force")),
        job=job,
    )
    return {
        "translations": [
            {"id": str(t.id), "language": t.language_code, "status": t.status, "quality": t.quality_score}
            for t in results
        ]
    }


def handle_audio_generation(db: Session, job: AiJob) -> dict[str, Any]:
    payload = job.input or {}
    lesson = _lesson(db, payload.get("lesson_id"))
    language = payload.get("language") or lesson.source_language
    version = db.get(LessonVersion, lesson.current_version_id) if lesson.current_version_id else None
    if version is None:
        raise NotFound("Lesson has no version")

    text = _spoken_text(db, lesson, version, language, payload.get("block_keys"))
    if not text.strip():
        raise NotFound("There is no text to read aloud for this lesson")

    provider = get_tts_provider()
    if provider is None:
        raise ProviderUnavailable(
            "Server-side audio generation needs a text-to-speech provider. "
            "Set OPENAI_API_KEY, or use the in-browser read-aloud control which works without a server."
        )

    audio, mime = provider.synthesize(text=text, language=language, voice=payload.get("voice"))
    storage = get_storage()
    key = storage.save(audio, content_type=mime)

    transcript = _vtt(db, lesson, version, language)
    transcript_key = storage.save(transcript.encode("utf-8"), content_type="text/vtt")

    asset = LessonAsset(
        school_id=lesson.school_id,
        lesson_id=lesson.id,
        lesson_version_id=version.id,
        kind=AssetKind.AUDIO.value,
        language_code=language,
        storage_key=key,
        mime_type=mime,
        byte_size=len(audio),
        duration_seconds=round(len(text.split()) / WORDS_PER_MINUTE * 60, 1),
        transcript=text,
        provider=provider.name,
        metadata_={"block_keys": payload.get("block_keys") or "all", "transcript_key": transcript_key},
    )
    db.add(asset)
    db.flush()
    return {"asset_id": str(asset.id), "storage_key": key, "provider": provider.name}


def handle_transcript_generation(db: Session, job: AiJob) -> dict[str, Any]:
    """Captions and a transcript are produced from lesson text - no model needed."""
    payload = job.input or {}
    lesson = _lesson(db, payload.get("lesson_id"))
    language = payload.get("language") or lesson.source_language
    version = db.get(LessonVersion, lesson.current_version_id) if lesson.current_version_id else None
    if version is None:
        raise NotFound("Lesson has no version")

    vtt = _vtt(db, lesson, version, language)
    storage = get_storage()
    key = storage.save(vtt.encode("utf-8"), content_type="text/vtt")

    asset = LessonAsset(
        school_id=lesson.school_id,
        lesson_id=lesson.id,
        lesson_version_id=version.id,
        kind=AssetKind.CAPTIONS.value,
        language_code=language,
        storage_key=key,
        mime_type="text/vtt",
        byte_size=len(vtt.encode("utf-8")),
        transcript=vtt,
        alt_text="Captions generated from the lesson text.",
        provider="athena",
        verified=True,
        metadata_={"estimated_timing": True, "words_per_minute": WORDS_PER_MINUTE},
    )
    db.add(asset)
    db.flush()
    return {"asset_id": str(asset.id), "storage_key": key, "cues": vtt.count("-->")}


def handle_simplified_explanation(db: Session, job: AiJob) -> dict[str, Any]:
    payload = job.input or {}
    lesson = _lesson(db, payload.get("lesson_id"))
    version = db.get(LessonVersion, lesson.current_version_id) if lesson.current_version_id else None
    if version is None:
        raise NotFound("Lesson has no version")

    orchestrator = Orchestrator(db)
    outcome = orchestrator.simplify(
        payload={
            "topic": lesson.topic,
            "grade_level": lesson.grade_level,
            "score_percent": payload.get("score_percent", 0),
            "missed_concepts": payload.get("missed_concepts") or [],
            "language": payload.get("language") or lesson.source_language,
        },
        school_id=job.school_id,
        user_id=job.created_by,
        entity_type="lesson",
        entity_id=str(lesson.id),
        job=job,
    )

    data = outcome.data
    new_blocks = [
        {
            "block_type": "explanation",
            "heading": "A simpler way to think about it",
            "body": data.get("simpler_explanation", ""),
            "accessibility": {"reading_level": "simple"},
        },
        {
            "block_type": "example",
            "heading": "Worked example",
            "body": data.get("worked_example", ""),
        },
    ]
    steps = data.get("step_by_step") or []
    if steps:
        new_blocks.insert(
            0,
            {
                "block_type": "explanation",
                "heading": "Step by step",
                "body": "\n".join(f"{i + 1}. {s}" for i, s in enumerate(steps)),
            },
        )
    if data.get("analogy"):
        new_blocks.append(
            {"block_type": "example", "heading": "An everyday comparison", "body": data["analogy"]}
        )
    if data.get("check_questions"):
        new_blocks.append(
            {
                "block_type": "exercise",
                "heading": "Try these",
                "body": "\n".join(
                    f"- {q.get('prompt')}" for q in data["check_questions"] if q.get("prompt")
                ),
            }
        )

    new_version = lessons.add_version(
        db,
        lesson=lesson,
        data={
            "title": f"{version.title} - simpler explanation",
            "summary": data.get("simpler_explanation"),
            "objectives": version.objectives,
            "duration_minutes": max(10, version.duration_minutes // 2),
            "difficulty": "foundational",
            "blocks": new_blocks,
            "accessibility_meta": {"reading_level": "simple", "generated_for_student": payload.get("student_id")},
        },
        created_by=job.created_by,
        change_note="Adaptive re-teach generated from assessment results",
        derived_from_version_id=version.id,
    )

    from app.models.learning import Intervention

    intervention = None
    if payload.get("intervention_id"):
        intervention = db.get(Intervention, uuid.UUID(str(payload["intervention_id"])))
    elif payload.get("student_id"):
        intervention = db.scalar(
            select(Intervention)
            .where(
                Intervention.student_id == uuid.UUID(str(payload["student_id"])),
                Intervention.status == "open",
                Intervention.kind == "reteach_foundational",
            )
            .order_by(Intervention.created_at.desc())
        )
    if intervention:
        intervention.payload = {
            **(intervention.payload or {}),
            "reteach_version_id": str(new_version.id),
        }
        intervention.status = "actioned"
        from datetime import UTC, datetime

        intervention.actioned_at = datetime.now(UTC).isoformat()
        intervention.actioned_by = job.created_by

    return {
        "lesson_id": str(lesson.id),
        "version_id": str(new_version.id),
        "degraded": outcome.degraded,
    }


def _spoken_text(
    db: Session, lesson: Lesson, version: LessonVersion, language: str, block_keys: list[str] | None
) -> str:
    if language != lesson.source_language:
        translation = db.scalar(
            select(LessonTranslation).where(
                LessonTranslation.lesson_version_id == version.id,
                LessonTranslation.language_code == language,
                LessonTranslation.status.in_(
                    [VariantStatus.APPROVED.value, VariantStatus.PUBLISHED.value]
                ),
            )
        )
        if translation:
            parts = [translation.title, translation.summary or ""]
            for block in translation.blocks or []:
                if block_keys and block.get("block_key") not in block_keys:
                    continue
                if block.get("heading"):
                    parts.append(block["heading"])
                if block.get("body"):
                    parts.append(block["body"])
            return "\n\n".join(p for p in parts if p)

    parts = [version.title, version.summary or ""]
    for block in lessons.blocks_for_version(db, version.id):
        if block_keys and block.block_key not in block_keys:
            continue
        if block.heading:
            parts.append(block.heading)
        if block.body:
            parts.append(block.body)
    return "\n\n".join(p for p in parts if p)


def _vtt(db: Session, lesson: Lesson, version: LessonVersion, language: str) -> str:
    blocks = lessons.blocks_for_version(db, version.id)
    cues: list[str] = ["WEBVTT", ""]
    cursor = 0.0
    for block in blocks:
        text = " ".join(p for p in [block.heading, block.body] if p).strip()
        if not text:
            continue
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        for sentence in sentences[:40]:
            duration = max(2.0, len(sentence.split()) / WORDS_PER_MINUTE * 60)
            cues.append(f"{_ts(cursor)} --> {_ts(cursor + duration)}")
            cues.append(sentence)
            cues.append("")
            cursor += duration
    return "\n".join(cues)


def _ts(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"


def handle_diagram_generation(db: Session, job: AiJob) -> dict[str, Any]:
    return imaging.handle_diagram_generation(db, job)


def handle_chat_translation(db: Session, job: AiJob) -> dict[str, Any]:
    from app.models.chat import ChatMessage, ChatRoom

    payload = job.input or {}
    message = db.get(ChatMessage, uuid.UUID(str(payload.get("message_id"))))
    if message is None:
        raise NotFound("Message not found")
    room = db.get(ChatRoom, message.room_id)
    if room is None:
        raise NotFound("Conversation not found")
    return chat_translation.translate_message(db, message=message, room=room, actor_id=job.created_by)


HANDLERS: dict[str, Callable[[Session, AiJob], dict[str, Any]]] = {
    "chat_translation": handle_chat_translation,
    "lesson_generation": handle_lesson_generation,
    "diagram_generation": handle_diagram_generation,
    "document_structuring": handle_document_structuring,
    "translation": handle_translation,
    "audio_generation": handle_audio_generation,
    "transcript_generation": handle_transcript_generation,
    "simplified_explanation": handle_simplified_explanation,
}
