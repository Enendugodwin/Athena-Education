"""Diagram generation: turns diagram blocks into real image assets."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ai.images import get_image_provider
from app.core.config import settings
from app.core.errors import NotFound
from app.models.ai import AiJob
from app.models.base import AssetKind
from app.models.lesson import Lesson, LessonAsset, LessonVersion
from app.services import diagrams
from app.services.lessons import blocks_for_version
from app.services.storage import get_storage

logger = logging.getLogger("athena.images")

IMAGEABLE_BLOCK_TYPES = {"diagram"}


def generate_for_lesson(
    db: Session,
    *,
    lesson: Lesson,
    version: LessonVersion,
    language: str,
    block_keys: list[str] | None = None,
    job_id: str | None = None,
) -> list[dict[str, Any]]:
    """Render an image for each diagram block. Deterministic SVG by default.

    The asset always carries the block's ``alt_text`` so the picture and its
    written description cannot drift apart.
    """
    created = _diagrams_for_blocks(
        db,
        lesson=lesson,
        version=version,
        language=language,
        block_keys=block_keys,
        job_id=job_id,
    )
    photo = _photo_for_lesson(db, lesson=lesson, version=version, language=language, job_id=job_id)
    if photo:
        created.append(photo)
    return created


def _photo_for_lesson(
    db: Session,
    *,
    lesson: Lesson,
    version: LessonVersion,
    language: str,
    job_id: str | None,
) -> dict[str, Any] | None:
    """Attach one licence-checked photograph of the topic, when one exists."""
    if settings.image_source != "web":
        return None

    from app.ai import web_images

    try:
        found = web_images.best_for_topic(lesson.topic, extra_terms=lesson.subject)
        if found is None:
            return None
        data, mime = web_images.fetch(found)
    except Exception as exc:  # noqa: BLE001 - a missing photo must not fail a lesson
        logger.warning("topic photograph unavailable for %s: %s", lesson.topic, exc)
        return None

    db.execute(
        delete(LessonAsset).where(
            LessonAsset.lesson_id == lesson.id,
            LessonAsset.kind == AssetKind.IMAGE.value,
        )
    )
    storage = get_storage()
    key = storage.save(data, content_type=mime)
    db.add(
        LessonAsset(
            school_id=lesson.school_id,
            lesson_id=lesson.id,
            lesson_version_id=version.id,
            block_key=None,
            kind=AssetKind.IMAGE.value,
            language_code=language,
            storage_key=key,
            mime_type=mime,
            byte_size=len(data),
            alt_text=found.description or found.title,
            provider="wikimedia",
            verified=False,
            metadata_={
                "credit": found.credit,
                "licence": found.licence,
                "author": found.author,
                "source_page": found.page_url,
                "caption": found.title,
                "generated_for_job": job_id,
            },
        )
    )
    db.flush()
    return {
        "block_key": None,
        "mime": mime,
        "provider": "wikimedia",
        "bytes": len(data),
        "licence": found.licence,
    }


def _diagrams_for_blocks(
    db: Session,
    *,
    lesson: Lesson,
    version: LessonVersion,
    language: str,
    block_keys: list[str] | None,
    job_id: str | None,
) -> list[dict[str, Any]]:
    requested = set(block_keys or [])
    blocks = [
        block
        for block in blocks_for_version(db, version.id)
        if block.block_type in IMAGEABLE_BLOCK_TYPES
        and (not requested or block.block_key in requested)
    ]
    if not blocks:
        return []

    storage = get_storage()
    hosted = get_image_provider()
    created: list[dict[str, Any]] = []

    for block in blocks:
        alt_text = (block.accessibility or {}).get("alt_text") or ""
        long_description = (block.accessibility or {}).get("long_description") or ""
        caption = _caption(lesson, block, alt_text)

        # Replacing keeps the operation idempotent: re-running never stacks images.
        db.execute(
            delete(LessonAsset).where(
                LessonAsset.lesson_id == lesson.id,
                LessonAsset.block_key == block.block_key,
                LessonAsset.kind.in_([AssetKind.DIAGRAM.value, AssetKind.IMAGE.value]),
            )
        )

        data, mime, provider = _render(lesson, block, alt_text, long_description, caption, hosted)

        key = storage.save(data, content_type=mime)
        db.add(
            LessonAsset(
                school_id=lesson.school_id,
                lesson_id=lesson.id,
                lesson_version_id=version.id,
                block_key=block.block_key,
                kind=AssetKind.DIAGRAM.value,
                language_code=language,
                storage_key=key,
                mime_type=mime,
                byte_size=len(data),
                alt_text=alt_text or block.heading or lesson.topic,
                provider=provider,
                verified=True,
                metadata_={
                    "caption": caption,
                    "rendered_from": "lesson_structure",
                    "generated_for_job": job_id,
                },
            )
        )
        created.append(
            {"block_key": block.block_key, "mime": mime, "provider": provider, "bytes": len(data)}
        )

    db.flush()
    return created


def handle_diagram_generation(db: Session, job: AiJob) -> dict[str, Any]:
    payload = job.input or {}
    lesson = db.get(Lesson, uuid.UUID(str(payload.get("lesson_id"))))
    if lesson is None:
        raise NotFound("Lesson not found")

    version_id = payload.get("lesson_version_id") or lesson.current_version_id
    version = db.get(LessonVersion, uuid.UUID(str(version_id))) if version_id else None
    if version is None:
        raise NotFound("Lesson version not found")

    created = generate_for_lesson(
        db,
        lesson=lesson,
        version=version,
        language=payload.get("language") or lesson.source_language,
        block_keys=payload.get("block_keys"),
        job_id=str(job.id),
    )
    if not created:
        return {"images": 0, "reason": "this lesson has no diagram blocks"}
    return {"images": len(created), "assets": created}


def _render(lesson: Lesson, block, alt_text: str, long_description: str, caption: str, hosted) -> tuple[bytes, str, str]:
    if hosted is not None:
        try:
            data, mime = hosted.generate(prompt=caption, alt_text=alt_text or lesson.topic)
            return data, mime, hosted.name
        except Exception as exc:  # noqa: BLE001 - provider boundary
            logger.warning("hosted image generation failed, falling back to SVG: %s", exc)

    nodes, layout = diagrams.nodes_from_block(
        topic=lesson.topic,
        heading=block.heading,
        body=block.body,
        structured=block.structured or {},
        alt_text=alt_text,
        long_description=long_description,
    )
    svg = diagrams.render(
        title=block.heading or lesson.topic,
        subtitle=alt_text or f"{lesson.subject} · {lesson.grade_level}",
        nodes=nodes,
        layout=layout,
        footer=long_description,
    )
    return svg, "image/svg+xml", "athena-svg"


def _caption(lesson: Lesson, block, alt_text: str) -> str:
    parts = [block.heading or lesson.topic, alt_text or block.body[:240]]
    return ". ".join(part.strip().rstrip(".") for part in parts if part and part.strip())
