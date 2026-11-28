"""Retrieval-augmented tutoring grounded in approved lesson content."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import get_embedding_provider, hybrid_rank
from app.ai.orchestrator import Orchestrator
from app.core.config import settings
from app.models.base import LessonStatus
from app.models.lesson import Lesson, LessonChunk
from app.services.serializers import asset_url


def retrieve(
    db: Session,
    *,
    school_id: uuid.UUID,
    question: str,
    lesson_id: uuid.UUID | None,
    language: str,
    top_k: int | None = None,
) -> list:
    chunk_query = select(LessonChunk).where(LessonChunk.school_id == school_id)
    # Never compare vectors produced by different embedding models.
    from app.ai.embeddings import get_embedding_provider

    provider = get_embedding_provider()
    chunk_query = chunk_query.where(LessonChunk.embedding_model == provider.name)
    if lesson_id:
        chunk_query = chunk_query.where(LessonChunk.lesson_id == lesson_id)
    else:
        published = select(Lesson.id).where(
            Lesson.school_id == school_id, Lesson.status == LessonStatus.PUBLISHED.value
        )
        chunk_query = chunk_query.where(LessonChunk.lesson_id.in_(published))

    chunks = list(db.scalars(chunk_query.limit(800)).all())
    if not chunks:
        return []

    # Prefer the learner's language, then fall back to whatever is indexed.
    preferred = [c for c in chunks if c.language_code == language]
    pool = preferred or chunks

    query_vector = provider.embed([question])[0]

    titles = {
        lesson.id: lesson.title
        for lesson in db.scalars(
            select(Lesson).where(Lesson.id.in_({c.lesson_id for c in pool}))
        ).all()
    }

    payload = [
        {
            "lesson_id": c.lesson_id,
            "lesson_title": titles.get(c.lesson_id, ""),
            "block_key": c.block_key,
            "text": c.text,
            "embedding": c.embedding,
        }
        for c in pool
    ]
    return hybrid_rank(
        question,
        query_vector,
        payload,
        top_k=top_k or settings.retrieval_top_k,
        min_score=settings.rag_min_score,
    )


def ask(
    db: Session,
    *,
    school_id: uuid.UUID,
    user_id: uuid.UUID,
    question: str,
    lesson_id: uuid.UUID | None,
    language: str,
    reading_level: str,
    accessibility_notes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    retrieved = retrieve(
        db,
        school_id=school_id,
        question=question,
        lesson_id=lesson_id,
        language=language,
    )

    if not retrieved:
        return {
            "answer": (
                "I do not have an approved lesson that covers that yet. Try asking your teacher, "
                "or open one of your lessons and ask again."
            ),
            "citations": [],
            "confidence": "none",
            "grounded": False,
            "provider": None,
            "degraded": False,
            "job_id": None,
        }

    context = "\n\n".join(f"[{i + 1}] {chunk.text}" for i, chunk in enumerate(retrieved))
    orchestrator = Orchestrator(db)
    outcome = orchestrator.tutor(
        payload={
            "question": question,
            "language": language,
            "reading_level": reading_level,
            "accessibility": accessibility_notes or {},
            "context": context,
            "excerpts": [chunk.text for chunk in retrieved],
        },
        school_id=school_id,
        user_id=user_id,
        entity_type="tutor_session",
    )

    used = outcome.data.get("used_excerpts") or []
    citations = [
        {
            "lesson_id": str(chunk.lesson_id),
            "lesson_title": chunk.lesson_title,
            "block_key": chunk.block_key,
            "excerpt": chunk.text[:280],
            "score": round(chunk.score, 3),
            "url": None,
        }
        for index, chunk in enumerate(retrieved)
        if not used or index in used
    ]

    return {
        "answer": outcome.data.get("answer", ""),
        "follow_up": outcome.data.get("follow_up"),
        "confidence": outcome.data.get("confidence", "medium"),
        "citations": citations,
        "grounded": True,
        "provider": outcome.provider,
        "model": outcome.model,
        "degraded": outcome.degraded,
        "job_id": str(outcome.job_id),
    }
