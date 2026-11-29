"""Teacher roll-call and a small recent-activity summary."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.deps import DbSession, TeacherOrAdmin
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.models.base import UserRole
from app.models.identity import ClassEnrollment, SchoolClass, Student
from app.models.learning import AttendanceRecord, LearningSession, Submission
from app.schemas.attendance import AttendanceBatchIn

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _class_for(db, class_id: uuid.UUID, principal) -> SchoolClass:
    row = db.get(SchoolClass, class_id)
    if row is None or row.school_id != principal.school_id_required:
        raise NotFound("Class not found")
    if principal.role == UserRole.TEACHER.value and row.teacher_id != principal.user_id:
        raise Forbidden("You can only take attendance for your assigned classes")
    return row


@router.get("/summary")
def attendance_summary(
    principal: TeacherOrAdmin,
    db: DbSession,
    day: Annotated[date | None, Query()] = None,
) -> dict:
    day = day or date.today()
    classes = select(SchoolClass.id).where(SchoolClass.school_id == principal.school_id_required)
    if principal.role == UserRole.TEACHER.value:
        classes = classes.where(SchoolClass.teacher_id == principal.user_id)
    class_ids = list(db.scalars(classes).all())
    total = db.scalar(
        select(func.count()).select_from(ClassEnrollment).where(
            ClassEnrollment.class_id.in_(class_ids), ClassEnrollment.status == "active"
        )
    ) if class_ids else 0
    counts = dict(
        db.execute(
            select(AttendanceRecord.status, func.count())
            .where(AttendanceRecord.class_id.in_(class_ids), AttendanceRecord.attendance_date == day)
            .group_by(AttendanceRecord.status)
        ).all()
    ) if class_ids else {}
    marked = sum(int(value) for value in counts.values())
    return {
        "date": day.isoformat(),
        "classes": len(class_ids),
        "enrolled": int(total or 0),
        "marked": marked,
        "unmarked": max(0, int(total or 0) - marked),
        "counts": {key: int(counts.get(key, 0)) for key in ("present", "late", "absent", "excused")},
    }


@router.get("/classes/{class_id}")
def class_attendance(
    class_id: uuid.UUID,
    principal: TeacherOrAdmin,
    db: DbSession,
    day: Annotated[date | None, Query()] = None,
) -> dict:
    day = day or date.today()
    klass = _class_for(db, class_id, principal)
    students = db.execute(
        select(Student)
        .join(ClassEnrollment, ClassEnrollment.student_id == Student.id)
        .where(ClassEnrollment.class_id == class_id, ClassEnrollment.status == "active")
        .order_by(Student.display_name)
    ).scalars().all()
    student_ids = [student.id for student in students]
    records = {
        row.student_id: row
        for row in db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.class_id == class_id,
                AttendanceRecord.attendance_date == day,
            )
        ).all()
    }
    since = datetime.now(UTC) - timedelta(days=7)
    activity = {
        student_id: (last_active, seconds or 0)
        for student_id, last_active, seconds in db.execute(
            select(LearningSession.student_id, func.max(LearningSession.started_at), func.sum(LearningSession.seconds_active))
            .where(LearningSession.student_id.in_(student_ids), LearningSession.started_at >= since)
            .group_by(LearningSession.student_id)
        ).all()
    } if student_ids else {}
    submissions = dict(
        db.execute(
            select(Submission.student_id, func.count())
            .where(Submission.student_id.in_(student_ids), Submission.created_at >= since)
            .group_by(Submission.student_id)
        ).all()
    ) if student_ids else {}
    return {
        "class_id": str(klass.id),
        "class_name": klass.name,
        "date": day.isoformat(),
        "students": [
            {
                "student_id": str(student.id),
                "display_name": student.display_name,
                "status": records[student.id].status if student.id in records else None,
                "note": records[student.id].note if student.id in records else None,
                "last_active_at": activity.get(student.id, (None, 0))[0].isoformat()
                if activity.get(student.id, (None, 0))[0]
                else None,
                "active_minutes_7d": round(activity.get(student.id, (None, 0))[1] / 60),
                "submissions_7d": int(submissions.get(student.id, 0)),
            }
            for student in students
        ],
    }


@router.put("/classes/{class_id}")
def save_class_attendance(
    class_id: uuid.UUID,
    payload: AttendanceBatchIn,
    principal: TeacherOrAdmin,
    db: DbSession,
) -> dict:
    klass = _class_for(db, class_id, principal)
    requested = {entry.student_id for entry in payload.entries}
    enrolled = set(
        db.scalars(
            select(ClassEnrollment.student_id).where(
                ClassEnrollment.class_id == class_id,
                ClassEnrollment.status == "active",
                ClassEnrollment.student_id.in_(requested),
            )
        ).all()
    )
    if requested != enrolled:
        raise ValidationFailed("Attendance can only be recorded for active learners in this class")

    to_clear = [entry.student_id for entry in payload.entries if entry.status == "not_recorded"]
    if to_clear:
        db.query(AttendanceRecord).filter(
            AttendanceRecord.class_id == class_id,
            AttendanceRecord.attendance_date == payload.attendance_date,
            AttendanceRecord.student_id.in_(to_clear),
        ).delete(synchronize_session=False)
    rows = [
        {
            "school_id": klass.school_id,
            "class_id": class_id,
            "student_id": entry.student_id,
            "attendance_date": payload.attendance_date,
            "status": entry.status,
            "note": entry.note,
            "marked_by": principal.user_id,
        }
        for entry in payload.entries
        if entry.status != "not_recorded"
    ]
    if rows:
        statement = pg_insert(AttendanceRecord).values(rows)
        db.execute(
            statement.on_conflict_do_update(
                constraint="uq_attendance_class_student_day",
                set_={
                    "status": statement.excluded.status,
                    "note": statement.excluded.note,
                    "marked_by": statement.excluded.marked_by,
                    "updated_at": func.now(),
                },
            )
        )
    db.flush()
    return class_attendance(class_id, principal, db, payload.attendance_date)
