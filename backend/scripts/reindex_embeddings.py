"""Re-embed every published lesson with the currently configured embedding provider.

Run this after changing embedding providers (for example from the offline hashing
embedder to a hosted model). Retrieval only compares vectors produced by the same
provider, so without a re-index the tutor would find no chunks.

    .venv/Scripts/python scripts/reindex_embeddings.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.ai.embeddings import get_embedding_provider  # noqa: E402
from app.core.db import owner_session  # noqa: E402
from app.models.base import LessonStatus  # noqa: E402
from app.models.lesson import Lesson, LessonTranslation, LessonVersion  # noqa: E402
from app.services.lessons import index_lesson  # noqa: E402
from app.services.translations import _index_translation  # noqa: E402


def main() -> int:
    provider = get_embedding_provider()
    print(f"embedding provider: {provider.name} (dimensions={getattr(provider, 'dimensions', 'n/a')})")

    with owner_session() as db:
        lessons = list(
            db.scalars(
                select(Lesson).where(Lesson.status == LessonStatus.PUBLISHED.value)
            ).all()
        )
        if not lessons:
            print("no published lessons to index")
            return 0

        total_chunks = 0
        total_translations = 0
        for lesson in lessons:
            version = db.get(LessonVersion, lesson.current_version_id) if lesson.current_version_id else None
            if version is None:
                continue
            chunks = index_lesson(db, version)
            total_chunks += chunks

            translations = db.scalars(
                select(LessonTranslation).where(
                    LessonTranslation.lesson_version_id == version.id,
                    LessonTranslation.status.in_(["approved", "published"]),
                )
            ).all()
            for translation in translations:
                _index_translation(db, lesson, version, translation)
                total_translations += 1

            print(f"  {lesson.title[:52]:54s} v{version.version}  chunks={chunks}")

    print(f"done: {len(lessons)} lesson(s), {total_chunks} chunk(s), {total_translations} translation(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
