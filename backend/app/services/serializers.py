"""Serialisation helpers - one place that decides what leaves the API."""

from __future__ import annotations

from typing import Any

from app.ai.orchestrator import provider_inventory
from app.core.config import settings
from app.models.ai import AiJob
from app.models.identity import School, SchoolClass, SchoolMember, Student, User
from app.models.language import Language, LanguageCapability
from app.models.learning import (
    AacBoard,
    AccessibilityProfile,
    Assessment,
    AssessmentItem,
    Intervention,
    MasteryRecord,
    Submission,
)
from app.models.lesson import (
    Lesson,
    LessonAsset,
    LessonAssignment,
    LessonTranslation,
    LessonVersion,
)
from app.models.resource import Inventory, Resource, ResourceTransfer, SustainabilityEvent
from app.services.storage import asset_url


def iso(value) -> str | None:
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def user_out(user: User) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "preferred_language": user.preferred_language,
        "is_active": user.is_active,
        "is_verified": user.is_verified,
        "last_login_at": iso(user.last_login_at),
        "created_at": iso(user.created_at),
    }


def membership_out(member: SchoolMember, school: School) -> dict[str, Any]:
    return {
        "school_id": str(member.school_id),
        "school_name": school.name,
        "role": member.role,
        "title": member.title,
        "status": member.status,
    }


def school_out(school: School) -> dict[str, Any]:
    return {
        "id": str(school.id),
        "name": school.name,
        "slug": school.slug,
        "country": school.country,
        "region": school.region,
        "timezone": school.timezone,
        "default_language": school.default_language,
        "contact_email": school.contact_email,
        "is_active": school.is_active,
        "settings": school.settings,
        "created_at": iso(school.created_at),
    }


def class_out(klass: SchoolClass, *, student_count: int | None = None, teacher_name: str | None = None) -> dict[str, Any]:
    data = {
        "id": str(klass.id),
        "name": klass.name,
        "grade_level": klass.grade_level,
        "subject_focus": klass.subject_focus,
        "teacher_id": str(klass.teacher_id) if klass.teacher_id else None,
        "teacher_name": teacher_name,
        "join_code": klass.join_code,
        "academic_year": klass.academic_year,
        "capacity": klass.capacity,
        "created_at": iso(klass.created_at),
    }
    if student_count is not None:
        data["student_count"] = student_count
    return data


def student_out(student: Student, *, user: User | None = None, class_ids: list[str] | None = None) -> dict[str, Any]:
    return {
        "id": str(student.id),
        "user_id": str(student.user_id),
        "display_name": student.display_name,
        "grade_level": student.grade_level,
        "preferred_language": student.preferred_language,
        "guardian_email": student.guardian_email,
        "consent_verified": student.consent_verified,
        "is_active": student.is_active,
        "email": user.email if user else None,
        "class_ids": class_ids or [],
        "created_at": iso(student.created_at),
    }


def block_out(block) -> dict[str, Any]:
    return {
        "id": str(block.id),
        "block_key": block.block_key,
        "ordinal": block.ordinal,
        "block_type": block.block_type,
        "heading": block.heading,
        "body": block.body,
        "structured": block.structured,
        "accessibility": block.accessibility,
        "word_count": block.word_count,
    }


def version_out(version: LessonVersion, blocks: list | None = None) -> dict[str, Any]:
    return {
        "id": str(version.id),
        "lesson_id": str(version.lesson_id),
        "version": version.version,
        "title": version.title,
        "summary": version.summary,
        "objectives": version.objectives,
        "duration_minutes": version.duration_minutes,
        "difficulty": version.difficulty,
        "status": version.status,
        "source_refs": version.source_refs,
        "accessibility_meta": version.accessibility_meta,
        "approved_at": version.approved_at,
        "created_at": iso(version.created_at),
        "blocks": [block_out(b) for b in blocks] if blocks is not None else None,
    }


def lesson_summary(lesson: Lesson, *, version: LessonVersion | None = None, translations: int = 0) -> dict[str, Any]:
    return {
        "id": str(lesson.id),
        "title": version.title if version else lesson.title,
        "subject": lesson.subject,
        "topic": lesson.topic,
        "grade_level": lesson.grade_level,
        "curriculum": lesson.curriculum,
        "source_language": lesson.source_language,
        "status": lesson.status,
        "origin": lesson.origin,
        "version": version.version if version else None,
        "current_version_id": str(lesson.current_version_id) if lesson.current_version_id else None,
        "translation_count": translations,
        "tags": lesson.tags,
        "published_at": lesson.published_at,
        "created_at": iso(lesson.created_at),
        "updated_at": iso(lesson.updated_at),
        "generation_meta": lesson.generation_meta,
    }


def translation_out(tr: LessonTranslation) -> dict[str, Any]:
    return {
        "id": str(tr.id),
        "lesson_id": str(tr.lesson_id),
        "lesson_version_id": str(tr.lesson_version_id),
        "language_code": tr.language_code,
        "status": tr.status,
        "title": tr.title,
        "objectives": tr.objectives,
        "summary": tr.summary,
        "blocks": tr.blocks,
        "provider": tr.provider,
        "model": tr.model,
        "completeness": round(tr.completeness, 4),
        "quality_score": round(tr.quality_score, 4),
        "quality_report": tr.quality_report,
        "glossary_applied": tr.glossary_applied,
        "reviewed_by": str(tr.reviewed_by) if tr.reviewed_by else None,
        "approved_at": tr.approved_at,
        "revision": tr.revision,
        "created_at": iso(tr.created_at),
        "degraded": (tr.provider or "").startswith("offline"),
    }


def asset_out(asset: LessonAsset) -> dict[str, Any]:
    return {
        "id": str(asset.id),
        "lesson_id": str(asset.lesson_id),
        "block_key": asset.block_key,
        "kind": asset.kind,
        "language_code": asset.language_code,
        "mime_type": asset.mime_type,
        "byte_size": asset.byte_size,
        "duration_seconds": asset.duration_seconds,
        "url": asset_url(asset.storage_key),
        "transcript": asset.transcript,
        "alt_text": asset.alt_text,
        "provider": asset.provider,
        "verified": asset.verified,
        "verified_by": asset.verified_by,
        "credit": (asset.metadata_ or {}).get("credit"),
        "licence": (asset.metadata_ or {}).get("licence"),
        "source_page": (asset.metadata_ or {}).get("source_page"),
        "caption": (asset.metadata_ or {}).get("caption"),
        "created_at": iso(asset.created_at),
    }


def assignment_out(assignment: LessonAssignment) -> dict[str, Any]:
    return {
        "id": str(assignment.id),
        "lesson_id": str(assignment.lesson_id),
        "class_id": str(assignment.class_id) if assignment.class_id else None,
        "student_id": str(assignment.student_id) if assignment.student_id else None,
        "due_date": assignment.due_date,
        "is_active": assignment.is_active,
        "created_at": iso(assignment.created_at),
    }


def assessment_item_out(item: AssessmentItem, *, include_answer: bool = True) -> dict[str, Any]:
    data = {
        "id": str(item.id),
        "ordinal": item.ordinal,
        "item_type": item.item_type,
        "prompt": item.prompt,
        "stimulus": item.stimulus,
        "options": item.options,
        "topic_tag": item.topic_tag,
        "points": item.points,
        "accessibility": item.accessibility,
    }
    if include_answer:
        data["correct_answer"] = item.correct_answer
        data["accepted_answers"] = item.accepted_answers
        data["rubric"] = item.rubric
        data["partial_credit_policy"] = item.partial_credit_policy
        data["explanation"] = item.explanation
    return data


def assessment_out(
    assessment: Assessment, *, items: list[AssessmentItem] | None = None, include_answers: bool = True
) -> dict[str, Any]:
    return {
        "id": str(assessment.id),
        "lesson_id": str(assessment.lesson_id) if assessment.lesson_id else None,
        "title": assessment.title,
        "topic": assessment.topic,
        "subject": assessment.subject,
        "language_code": assessment.language_code,
        "difficulty": assessment.difficulty,
        "passing_score": assessment.passing_score,
        "duration_minutes": assessment.duration_minutes,
        "instructions": assessment.instructions,
        "supports_aac": assessment.supports_aac,
        "status": assessment.status,
        "quality_weight": assessment.quality_weight,
        "review_notes": assessment.review_notes,
        "reviewed_at": iso(assessment.reviewed_at),
        "created_at": iso(assessment.created_at),
        "items": [assessment_item_out(i, include_answer=include_answers) for i in items] if items is not None else None,
    }


def submission_out(submission: Submission) -> dict[str, Any]:
    return {
        "id": str(submission.id),
        "assessment_id": str(submission.assessment_id),
        "student_id": str(submission.student_id),
        "answers": submission.answers,
        "item_results": submission.item_results,
        "score": submission.score,
        "max_score": submission.max_score,
        "percentage": submission.percentage,
        "status": submission.status,
        "language_code": submission.language_code,
        "input_mode": submission.input_mode,
        "attempt_number": submission.attempt_number,
        "client_submission_id": submission.client_submission_id,
        "offline_created_at": submission.offline_created_at,
        "synced_at": submission.synced_at,
        "graded_at": submission.graded_at,
        "created_at": iso(submission.created_at),
    }


def mastery_out(record: MasteryRecord) -> dict[str, Any]:
    return {
        "id": str(record.id),
        "student_id": str(record.student_id),
        "subject": record.subject,
        "topic": record.topic,
        "mastery_score": round(record.mastery_score, 4),
        "attempts": record.attempts,
        "correct_streak": record.correct_streak,
        "level": record.level,
        "trend": record.trend,
        "intervention_flagged": record.intervention_flagged,
        "history": record.history,
        "next_review_at": iso(record.next_review_at),
        "updated_at": iso(record.updated_at),
    }


def intervention_out(record: Intervention) -> dict[str, Any]:
    return {
        "id": str(record.id),
        "student_id": str(record.student_id),
        "kind": record.kind,
        "topic": record.topic,
        "rationale": record.rationale,
        "payload": record.payload,
        "status": record.status,
        "created_at": iso(record.created_at),
        "actioned_at": record.actioned_at,
    }


def accessibility_out(profile: AccessibilityProfile) -> dict[str, Any]:
    return {
        "id": str(profile.id),
        "user_id": str(profile.user_id),
        "student_id": str(profile.student_id) if profile.student_id else None,
        "display_name": profile.display_name,
        "is_default": profile.is_default,
        "screen_reader_optimized": profile.screen_reader_optimized,
        "high_contrast": profile.high_contrast,
        "font_scale": profile.font_scale,
        "audio_descriptions": profile.audio_descriptions,
        "math_accessible": profile.math_accessible,
        "captions_enabled": profile.captions_enabled,
        "transcripts_enabled": profile.transcripts_enabled,
        "caption_size": profile.caption_size,
        "visual_notifications": profile.visual_notifications,
        "sign_language_code": profile.sign_language_code,
        "aac_enabled": profile.aac_enabled,
        "aac_board_id": str(profile.aac_board_id) if profile.aac_board_id else None,
        "text_only_input": profile.text_only_input,
        "tts_output": profile.tts_output,
        "voice_input_enabled": profile.voice_input_enabled,
        "reduced_motion": profile.reduced_motion,
        "keyboard_navigation": profile.keyboard_navigation,
        "simplified_language": profile.simplified_language,
        "extended_time": profile.extended_time,
        "preferred_pace": profile.preferred_pace,
        "preferred_format": profile.preferred_format,
        "language_code": profile.language_code,
        "extras": profile.extras,
        "updated_at": iso(profile.updated_at),
    }


def aac_board_out(board: AacBoard) -> dict[str, Any]:
    return {
        "id": str(board.id),
        "name": board.name,
        "language_code": board.language_code,
        "owner_student_id": str(board.owner_student_id) if board.owner_student_id else None,
        "is_shared": board.is_shared,
        "grid_columns": board.grid_columns,
        "symbols": board.symbols,
        "created_at": iso(board.created_at),
    }


def resource_out(resource: Resource) -> dict[str, Any]:
    return {
        "id": str(resource.id),
        "name": resource.name,
        "category": resource.category,
        "subject": resource.subject,
        "grade_level": resource.grade_level,
        "isbn": resource.isbn,
        "unit": resource.unit,
        "unit_weight_kg": resource.unit_weight_kg,
        "unit_value_usd": resource.unit_value_usd,
        "co2e_per_unit_kg": resource.co2e_per_unit_kg,
        "description": resource.description,
    }


def inventory_out(item: Inventory, resource: Resource | None = None) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "resource_id": str(item.resource_id),
        "resource_name": resource.name if resource else None,
        "category": resource.category if resource else None,
        "quantity": item.quantity,
        "reserved_quantity": item.reserved_quantity,
        "needed_quantity": item.needed_quantity,
        "available_quantity": item.quantity - item.reserved_quantity,
        "condition": item.condition,
        "location": item.location,
        "reorder_level": item.reorder_level,
        "priority": item.priority,
        "notes": item.notes,
        "last_counted_at": iso(item.last_counted_at),
        "school_id": str(item.school_id),
    }


def transfer_out(transfer: ResourceTransfer, resource: Resource | None = None, names: dict | None = None) -> dict[str, Any]:
    names = names or {}
    return {
        "id": str(transfer.id),
        "resource_id": str(transfer.resource_id),
        "resource_name": resource.name if resource else None,
        "from_school_id": str(transfer.from_school_id),
        "from_school_name": names.get(str(transfer.from_school_id)),
        "to_school_id": str(transfer.to_school_id),
        "to_school_name": names.get(str(transfer.to_school_id)),
        "quantity": transfer.quantity,
        "status": transfer.status,
        "priority": transfer.priority,
        "distance_km": transfer.distance_km,
        "match_score": round(transfer.match_score, 4),
        "match_factors": transfer.match_factors,
        "rationale": transfer.rationale,
        "transport_mode": transfer.transport_mode,
        "recommended_by": transfer.recommended_by,
        "approved_at": iso(transfer.approved_at),
        "completed_at": iso(transfer.completed_at),
        "verified": transfer.verified,
        "rejection_reason": transfer.rejection_reason,
        "created_at": iso(transfer.created_at),
    }


def sustainability_out(event: SustainabilityEvent) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "event_type": event.event_type,
        "resource_id": str(event.resource_id) if event.resource_id else None,
        "transfer_id": str(event.transfer_id) if event.transfer_id else None,
        "quantity": event.quantity,
        "weight_kg": event.weight_kg,
        "co2e_kg": event.co2e_kg,
        "value_usd": event.value_usd,
        "verified": event.verified,
        "notes": event.notes,
        "created_at": iso(event.created_at),
    }


def ai_job_out(job: AiJob) -> dict[str, Any]:
    return {
        "id": str(job.id),
        "kind": job.kind,
        "status": job.status,
        "provider": job.provider,
        "model": job.model,
        "prompt_key": job.prompt_key,
        "prompt_version": job.prompt_version,
        "progress": job.progress,
        "attempts": job.attempts,
        "input_tokens": job.input_tokens,
        "output_tokens": job.output_tokens,
        "cost_usd": round(job.cost_usd, 6),
        "latency_ms": job.latency_ms,
        "used_fallback": job.used_fallback,
        "degraded": job.degraded,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "entity_type": job.entity_type,
        "entity_id": job.entity_id,
        "created_at": iso(job.created_at),
        "finished_at": iso(job.finished_at),
        "result": job.result,
    }


def language_out(language: Language, capabilities: list[LanguageCapability] | None = None) -> dict[str, Any]:
    return {
        "code": language.code,
        "name": language.name,
        "native_name": language.native_name,
        "bcp47": language.bcp47,
        "script": language.script,
        "direction": language.direction,
        "region": language.region,
        "speakers_millions": language.speakers_millions,
        "is_priority": language.is_priority,
        "capabilities": [
            {
                "capability": c.capability,
                "declared_level": c.level,
                "declared_provider": c.provider,
                "quality_note": c.quality_note,
                "reviewer_count": c.reviewer_count,
            }
            for c in (capabilities or [])
        ],
    }


def platform_status() -> dict[str, Any]:
    return {
        "ai_mode": settings.ai_mode,
        "providers": provider_inventory(),
        "offline_fallback_enabled": settings.offline_provider_enabled,
        "pgvector_enabled": settings.pgvector_enabled,
        "storage_backend": settings.storage_backend,
    }
