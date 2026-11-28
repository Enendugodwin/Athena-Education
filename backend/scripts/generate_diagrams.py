"""Render diagram images for every published lesson.

Useful after enabling images for lessons created before the feature existed.

    .venv/Scripts/python scripts/generate_diagrams.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.db import owner_session  # noqa: E402
from app.models.base import LessonStatus  # noqa: E402
from app.models.lesson import Lesson, LessonVersion  # noqa: E402
from app.services import imaging  # noqa: E402


def main() -> int:
    with owner_session() as db:
        lessons = list(
            db.scalars(select(Lesson).where(Lesson.status == LessonStatus.PUBLISHED.value)).all()
        )
        total = 0
        for lesson in lessons:
            version = db.get(LessonVersion, lesson.current_version_id) if lesson.current_version_id else None
            if version is None:
                continue
            created = imaging.generate_for_lesson(
                db, lesson=lesson, version=version, language=lesson.source_language
            )
            total += len(created)
            print(f"  {lesson.title[:52]:54s} images={len(created)}")
    print(f"done: {len(lessons)} lesson(s), {total} image(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
