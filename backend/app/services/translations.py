"""Translation pipeline: glossary-aware translation, quality gates, human review."""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.orchestrator import Orchestrator
from app.core.config import settings
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.security import utcnow
from app.models.base import VariantStatus
from app.models.language import Language, LanguageGlossary
from app.models.lesson import ContentBlock, Lesson, LessonTranslation, LessonVersion
from app.models.ai import AiJob, TranslationReview
from app.services import audit
from app.services.lessons import blocks_for_version, index_lesson

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
FORMULA_RE = re.compile(r"[A-Za-z0-9]+\s*=\s*[A-Za-z0-9\s+\-*/^().]+")


def glossary_for(db: Session, language_code: str, subject: str) -> dict[str, str]:
    rows = db.scalars(
        select(LanguageGlossary).where(
            LanguageGlossary.language_code == language_code,
            LanguageGlossary.subject == subject,
        )
    ).all()
    if not rows:
        rows = db.scalars(
            select(LanguageGlossary).where(LanguageGlossary.language_code == language_code)
        ).all()
    return {row.term: row.translation for row in rows}


def _segments(version: LessonVersion, blocks: list[ContentBlock]) -> list[dict[str, str]]:
    segments = [{"key": "title", "text": version.title}]
    if version.summary:
        segments.append({"key": "summary", "text": version.summary})
    for index, objective in enumerate(version.objectives or []):
        segments.append({"key": f"objective:{index}", "text": str(objective)})
    for block in blocks:
        if block.heading:
            segments.append({"key": f"{block.block_key}:heading", "text": block.heading})
        if block.body:
            segments.append({"key": f"{block.block_key}:body", "text": block.body})
        alt = (block.accessibility or {}).get("alt_text")
        if alt:
            segments.append({"key": f"{block.block_key}:alt_text", "text": alt})
    return segments


def quality_check(
    *,
    source_segments: list[dict[str, str]],
    translated: list[dict[str, str]],
    glossary: dict[str, str],
) -> dict[str, Any]:
    """Deterministic checks that never need a model."""
    source_map = {s["key"]: s["text"] for s in source_segments}
    target_map = {s["key"]: s["text"] for s in translated}

    missing = [k for k in source_map if k not in target_map]
    empty = [k for k, v in target_map.items() if not str(v).strip()]
    completeness = (len(source_map) - len(missing) - len(empty)) / len(source_map) if source_map else 1.0

    number_issues: list[dict] = []
    formula_issues: list[dict] = []
    glossary_issues: list[dict] = []

    for key, source in source_map.items():
        target = target_map.get(key, "")
        if not target:
            continue
        src_numbers = NUMBER_RE.findall(source)
        tgt_numbers = NUMBER_RE.findall(target)
        if src_numbers != tgt_numbers:
            number_issues.append({"key": key, "source": src_numbers, "target": tgt_numbers})
        src_formulas = set(FORMULA_RE.findall(source))
        for formula in src_formulas:
            if formula.strip() not in target:
                formula_issues.append({"key": key, "formula": formula.strip()})
        for term, translation in glossary.items():
            if term.lower() in source.lower() and translation.lower() not in target.lower():
                glossary_issues.append({"key": key, "term": term, "expected": translation})

    penalties = (
        len(missing) * 0.15
        + len(empty) * 0.15
        + len(number_issues) * 0.20
        + len(formula_issues) * 0.15
        + len(glossary_issues) * 0.05
    )
    score = max(0.0, min(1.0, 0.6 * completeness + 0.4 * (1.0 - min(1.0, penalties))))

    issues = (
        [{"type": "missing", "key": k} for k in missing]
        + [{"type": "empty", "key": k} for k in empty]
        + [{"type": "number", **i} for i in number_issues]
        + [{"type": "formula", **i} for i in formula_issues[:20]]
        + [{"type": "glossary", **i} for i in glossary_issues[:20]]
    )

    return {
        "completeness": round(completeness, 4),
        "quality_score": round(score, 4),
        "issues": issues,
        "counts": {
            "missing": len(missing),
            "empty": len(empty),
            "numbers": len(number_issues),
            "formulas": len(formula_issues),
            "glossary": len(glossary_issues),
        },
        "glossary_terms": len(glossary),
    }


def _pack(
    version: LessonVersion,
    translated: list[dict[str, str]],
    blocks: list[ContentBlock],
) -> dict[str, Any]:
    by_key = {seg["key"]: seg["text"] for seg in translated}
    block_map = {b.block_key: b for b in blocks}
    out_blocks: list[dict] = []
    for block in blocks:
        entry = {
            "block_key": block.block_key,
            "block_type": block.block_type,
            "heading": by_key.get(f"{block.block_key}:heading", block.heading),
            "body": by_key.get(f"{block.block_key}:body", block.body),
            "structured": block.structured,
            "accessibility": {
                **(block.accessibility or {}),
            },
            "ordinal": block.ordinal,
        }
        if f"{block.block_key}:alt_text" in by_key:
            entry["accessibility"]["alt_text"] = by_key[f"{block.block_key}:alt_text"]
        if block.block_key in block_map:
            entry.setdefault("source_block_id", str(block.id))
        out_blocks.append(entry)

    objectives = [
        by_key.get(f"objective:{i}", str(obj)) for i, obj in enumerate(version.objectives or [])
    ]
    return {
        "title": by_key.get("title", version.title),
        "summary": by_key.get("summary", version.summary),
        "objectives": objectives,
        "blocks": out_blocks,
    }


def translate_version(
    db: Session,
    *,
    lesson: Lesson,
    version: LessonVersion,
    languages: list[str],
    actor_id: uuid.UUID,
    force: bool = False,
    job: AiJob | None = None,
) -> list[LessonTranslation]:
    blocks = blocks_for_version(db, version.id)
    if not blocks:
        raise ValidationFailed("This lesson version has no blocks to translate")
    if len(blocks) > settings.max_translation_blocks:
        raise ValidationFailed("This lesson is too large to translate in one job")

    source_segments = _segments(version, blocks)
    orchestrator = Orchestrator(db)
    results: list[LessonTranslation] = []

    for code in languages:
        language = db.get(Language, code)
        if language is None:
            raise NotFound(f"Language '{code}' is not in the registry")
        if code == lesson.source_language:
            continue

        existing = db.scalar(
            select(LessonTranslation).where(
                LessonTranslation.lesson_version_id == version.id,
                LessonTranslation.language_code == code,
            )
        )
        if existing and existing.status in {VariantStatus.APPROVED.value, VariantStatus.PUBLISHED.value} and not force:
            results.append(existing)
            continue

        glossary = glossary_for(db, code, lesson.subject)
        outcome = orchestrator.translate(
            payload={
                "source_language": lesson.source_language,
                "target_language": code,
                "target_name": f"{language.name} ({language.native_name})",
                "glossary": glossary,
                "segments": source_segments,
            },
            school_id=lesson.school_id,
            user_id=actor_id,
            entity_type="lesson",
            entity_id=str(lesson.id),
            job=job if len(languages) == 1 else None,
            privacy_local_only=False,
        )

        translated = outcome.data.get("segments") or []
        if not isinstance(translated, list):
            raise ValidationFailed("Translation provider returned an unexpected payload")

        report = quality_check(
            source_segments=source_segments, translated=translated, glossary=glossary
        )
        packed = _pack(version, translated, blocks)

        degraded = not outcome.is_model_output
        status = (
            VariantStatus.NEEDS_REVIEW.value
            if degraded or report["quality_score"] < 0.75 or report["completeness"] < 1.0
            else VariantStatus.MACHINE_TRANSLATED.value
        )

        if existing:
            existing.title = packed["title"]
            existing.summary = packed["summary"]
            existing.objectives = packed["objectives"]
            existing.blocks = packed["blocks"]
            existing.provider = outcome.provider
            existing.model = outcome.model
            existing.completeness = report["completeness"]
            existing.quality_score = report["quality_score"]
            existing.quality_report = report
            existing.glossary_applied = report["glossary_terms"]
            existing.status = status
            existing.revision += 1
            translation = existing
        else:
            translation = LessonTranslation(
                school_id=lesson.school_id,
                lesson_id=lesson.id,
                lesson_version_id=version.id,
                language_code=code,
                status=status,
                title=packed["title"],
                summary=packed["summary"],
                objectives=packed["objectives"],
                blocks=packed["blocks"],
                provider=outcome.provider,
                model=outcome.model,
                completeness=report["completeness"],
                quality_score=report["quality_score"],
                quality_report=report,
                glossary_applied=report["glossary_terms"],
            )
            db.add(translation)
        db.flush()
        results.append(translation)

    if job is not None:
        job.result = {
            **(job.result or {}),
            "languages": [t.language_code for t in results],
            "translation_ids": [str(t.id) for t in results],
            "statuses": {t.language_code: t.status for t in results},
        }
        db.flush()
    return results


def review_translation(
    db: Session,
    *,
    translation: LessonTranslation,
    reviewer_id: uuid.UUID,
    decision: str,
    notes: str | None,
    checklist: dict,
) -> LessonTranslation:
    if decision not in {"approved", "changes_requested", "rejected"}:
        raise ValidationFailed("Unknown review decision")

    review = TranslationReview(
        school_id=translation.school_id,
        translation_id=translation.id,
        reviewer_id=reviewer_id,
        decision=decision,
        notes=notes,
        checklist=checklist,
    )
    db.add(review)

    if decision == "approved":
        translation.status = VariantStatus.APPROVED.value
        translation.reviewed_by = reviewer_id
        translation.approved_at = utcnow().isoformat()
        version = db.get(LessonVersion, translation.lesson_version_id)
        if version is not None:
            lesson = db.get(Lesson, translation.lesson_id)
            if lesson is not None and lesson.status == "published":
                translation.status = VariantStatus.PUBLISHED.value
                _index_translation(db, lesson, version, translation)
    elif decision == "rejected":
        translation.status = VariantStatus.REJECTED.value
        translation.reviewed_by = reviewer_id
    else:
        translation.status = VariantStatus.NEEDS_REVIEW.value
        translation.reviewed_by = reviewer_id

    db.flush()
    return translation


def _index_translation(db: Session, lesson: Lesson, version: LessonVersion, translation: LessonTranslation) -> None:
    """Index the approved translation so the tutor can answer in that language."""
    from app.ai.embeddings import get_embedding_provider
    from app.models.lesson import LessonChunk

    db.query(LessonChunk).filter(
        LessonChunk.lesson_version_id == version.id,
        LessonChunk.language_code == translation.language_code,
    ).delete(synchronize_session=False)

    provider = get_embedding_provider()
    texts: list[str] = []
    keys: list[str | None] = []
    if translation.summary:
        texts.append(f"{translation.title}. {translation.summary}")
        keys.append("summary")
    for block in translation.blocks or []:
        body = (block.get("body") or "").strip()
        if len(body) < 40:
            continue
        heading = block.get("heading")
        texts.append(f"{heading}. {body}" if heading else body)
        keys.append(block.get("block_key"))
    if not texts:
        return
    for text, key, vector in zip(texts, keys, provider.embed(texts), strict=False):
        db.add(
            LessonChunk(
                school_id=lesson.school_id,
                lesson_id=lesson.id,
                lesson_version_id=version.id,
                language_code=translation.language_code,
                block_key=key,
                text=text,
                embedding=vector,
                embedding_model=provider.name,
            )
        )
    db.flush()


def apply_correction(
    db: Session, *, translation: LessonTranslation, payload: dict, actor_id: uuid.UUID
) -> LessonTranslation:
    if translation.status in {VariantStatus.PUBLISHED.value}:
        raise Conflict("Published translations cannot be edited directly; create a new revision")
    if payload.get("title") is not None:
        translation.title = payload["title"]
    if payload.get("summary") is not None:
        translation.summary = payload["summary"]
    if payload.get("objectives") is not None:
        translation.objectives = payload["objectives"]
    if payload.get("blocks") is not None:
        translation.blocks = payload["blocks"]
        translation.completeness = 1.0 if all(b.get("body") for b in payload["blocks"]) else translation.completeness
    translation.reviewed_by = actor_id
    translation.revision += 1
    db.flush()
    return translation
