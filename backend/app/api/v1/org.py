"""Schools, classes, students, staff and consent."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.deps import (
    AdminOnly,
    CurrentPrincipal,
    DbSession,
    SchoolMemberAny,
    StudentOnly,
    TeacherOrAdmin,
)
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.security import hash_password, invite_code
from app.models.base import ConsentType, UserRole
from app.models.identity import (
    ClassEnrollment,
    ConsentRecord,
    School,
    SchoolClass,
    SchoolMember,
    Student,
    User,
)
from app.models.learning import AccessibilityProfile
from app.models.lesson import LessonAssignment
from app.schemas.org import (
    ClassCreate,
    ClassUpdate,
    ConsentIn,
    EnrollmentCreate,
    SchoolUpdate,
    StudentCreate,
    StudentUpdate,
    UserCreate,
    UserUpdate,
)
from app.services import audit
from app.services.serializers import class_out, iso, school_out, student_out, user_out

router = APIRouter(tags=["organisation"])
Principal = SchoolMemberAny


# --------------------------------------------------------------------- schools
@router.get("/schools")
def list_schools(principal: CurrentPrincipal, db: DbSession) -> list[dict]:
    if principal.is_platform_admin:
        return [school_out(s) for s in db.scalars(select(School).order_by(School.name)).all()]
    school = db.get(School, principal.school_id_required)
    return [school_out(school)] if school else []


@router.get("/schools/current")
def current_school(principal: CurrentPrincipal, db: DbSession) -> dict:
    school = db.get(School, principal.school_id_required)
    if school is None:
        raise NotFound("School not found")
    return school_out(school)


@router.patch("/schools/current")
def update_school(payload: SchoolUpdate, request: Request, principal: AdminOnly, db: DbSession) -> dict:
    school = db.get(School, principal.school_id_required)
    if school is None:
        raise NotFound("School not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(school, field, value)
    audit.record(
        db,
        action="school.updated",
        school_id=school.id,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="school",
        entity_id=str(school.id),
        metadata=payload.model_dump(exclude_unset=True),
        request=request,
    )
    db.flush()
    return school_out(school)


@router.get("/schools/overview")
def school_overview(principal: AdminOnly, db: DbSession) -> dict:
    school_id = principal.school_id_required
    counts = {
        "teachers": db.scalar(
            select(func.count())
            .select_from(SchoolMember)
            .where(SchoolMember.school_id == school_id, SchoolMember.role == UserRole.TEACHER.value)
        ),
        "students": db.scalar(
            select(func.count()).select_from(Student).where(Student.school_id == school_id)
        ),
        "classes": db.scalar(
            select(func.count()).select_from(SchoolClass).where(SchoolClass.school_id == school_id)
        ),
    }
    from app.models.lesson import Lesson, LessonTranslation
    from app.models.learning import Submission
    from app.models.resource import Inventory, ResourceTransfer

    published = db.scalar(
        select(func.count())
        .select_from(Lesson)
        .where(Lesson.school_id == school_id, Lesson.status == "published")
    )
    drafts = db.scalar(
        select(func.count())
        .select_from(Lesson)
        .where(Lesson.school_id == school_id, Lesson.status.in_(["draft", "in_review"]))
    )
    translations = db.scalar(
        select(func.count()).select_from(LessonTranslation).where(LessonTranslation.school_id == school_id)
    )
    submissions = db.scalar(
        select(func.count()).select_from(Submission).where(Submission.school_id == school_id)
    )
    low_stock = db.scalar(
        select(func.count())
        .select_from(Inventory)
        .where(
            Inventory.school_id == school_id,
            Inventory.needed_quantity > Inventory.quantity,
        )
    )
    pending_transfers = db.scalar(
        select(func.count())
        .select_from(ResourceTransfer)
        .where(
            ResourceTransfer.school_id == school_id,
            ResourceTransfer.status.in_(["recommended", "requested", "approved"]),
        )
    )
    return {
        "counts": {**counts, "published_lessons": published, "draft_lessons": drafts},
        "translations": translations,
        "submissions": submissions,
        "inventory": {"lines_below_need": low_stock, "pending_transfers": pending_transfers},
    }


# --------------------------------------------------------------------- classes
@router.get("/classes")
def list_classes(principal: Principal, db: DbSession) -> list[dict]:
    query = select(SchoolClass).where(SchoolClass.school_id == principal.school_id_required)
    if principal.role == UserRole.TEACHER.value:
        query = query.where(
            or_(SchoolClass.teacher_id == principal.user_id, SchoolClass.teacher_id.is_(None))
        )
    classes = list(db.scalars(query.order_by(SchoolClass.grade_level, SchoolClass.name)).all())

    counts = dict(
        db.execute(
            select(ClassEnrollment.class_id, func.count())
            .where(ClassEnrollment.status == "active")
            .group_by(ClassEnrollment.class_id)
        ).all()
    )
    teacher_ids = {c.teacher_id for c in classes if c.teacher_id}
    teachers = {
        u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(teacher_ids))).all()
    } if teacher_ids else {}
    return [
        class_out(c, student_count=int(counts.get(c.id, 0)), teacher_name=teachers.get(c.teacher_id))
        for c in classes
    ]


@router.post("/classes", status_code=status.HTTP_201_CREATED)
def create_class(payload: ClassCreate, request: Request, principal: TeacherOrAdmin, db: DbSession) -> dict:
    school_id = principal.school_id_required
    if payload.teacher_id:
        member = db.scalar(
            select(SchoolMember).where(
                SchoolMember.school_id == school_id,
                SchoolMember.user_id == payload.teacher_id,
                SchoolMember.role == UserRole.TEACHER.value,
            )
        )
        if member is None:
            raise NotFound("Teacher not found in this school")
    klass = SchoolClass(
        school_id=school_id,
        name=payload.name,
        grade_level=payload.grade_level,
        subject_focus=payload.subject_focus,
        teacher_id=payload.teacher_id or (principal.user_id if principal.role == UserRole.TEACHER.value else None),
        join_code=invite_code(),
        academic_year=payload.academic_year,
        capacity=payload.capacity,
    )
    db.add(klass)
    db.flush()
    audit.record(
        db,
        action="class.created",
        school_id=school_id,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="class",
        entity_id=str(klass.id),
        request=request,
    )
    return class_out(klass, student_count=0)


@router.get("/classes/{class_id}")
def get_class(class_id: uuid.UUID, principal: Principal, db: DbSession) -> dict:
    klass = db.get(SchoolClass, class_id)
    if klass is None or klass.school_id != principal.school_id_required:
        raise NotFound("Class not found")
    return class_out(klass)


@router.patch("/classes/{class_id}")
def update_class(class_id: uuid.UUID, payload: ClassUpdate, principal: TeacherOrAdmin, db: DbSession) -> dict:
    klass = db.get(SchoolClass, class_id)
    if klass is None or klass.school_id != principal.school_id_required:
        raise NotFound("Class not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(klass, field, value)
    db.flush()
    return class_out(klass)


@router.delete("/classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_class(class_id: uuid.UUID, request: Request, principal: AdminOnly, db: DbSession) -> None:
    klass = db.get(SchoolClass, class_id)
    if klass is None or klass.school_id != principal.school_id_required:
        raise NotFound("Class not found")
    db.delete(klass)
    audit.record(
        db,
        action="class.deleted",
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="class",
        entity_id=str(class_id),
        request=request,
    )


@router.post("/classes/{class_id}/enrollments", status_code=status.HTTP_201_CREATED)
def enroll(class_id: uuid.UUID, payload: EnrollmentCreate, principal: TeacherOrAdmin, db: DbSession) -> dict:
    school_id = principal.school_id_required
    klass = db.get(SchoolClass, class_id)
    student = db.get(Student, payload.student_id)
    if klass is None or klass.school_id != school_id:
        raise NotFound("Class not found")
    if student is None or student.school_id != school_id:
        raise NotFound("Student not found")

    existing = db.scalar(
        select(ClassEnrollment).where(
            ClassEnrollment.class_id == class_id, ClassEnrollment.student_id == student.id
        )
    )
    if existing:
        existing.status = "active"
        db.flush()
        return {"id": str(existing.id), "status": existing.status}

    enrollment = ClassEnrollment(school_id=school_id, class_id=class_id, student_id=student.id)
    db.add(enrollment)
    db.flush()
    return {"id": str(enrollment.id), "status": enrollment.status}


@router.delete("/classes/{class_id}/enrollments/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def unenroll(class_id: uuid.UUID, student_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> None:
    enrollment = db.scalar(
        select(ClassEnrollment).where(
            ClassEnrollment.class_id == class_id,
            ClassEnrollment.student_id == student_id,
            ClassEnrollment.school_id == principal.school_id_required,
        )
    )
    if enrollment is None:
        raise NotFound("Enrollment not found")
    enrollment.status = "inactive"
    db.flush()


@router.get("/classes/{class_id}/students")
def class_students(class_id: uuid.UUID, principal: TeacherOrAdmin, db: DbSession) -> list[dict]:
    school_id = principal.school_id_required
    klass = db.get(SchoolClass, class_id)
    if klass is None or klass.school_id != school_id:
        raise NotFound("Class not found")
    rows = db.execute(
        select(Student, User)
        .join(ClassEnrollment, ClassEnrollment.student_id == Student.id)
        .join(User, User.id == Student.user_id)
        .where(ClassEnrollment.class_id == class_id, ClassEnrollment.status == "active")
        .order_by(Student.display_name)
    ).all()
    return [student_out(s, user=u) for s, u in rows]


# -------------------------------------------------------------------- students
@router.get("/students")
def list_students(
    principal: TeacherOrAdmin,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict]:
    school_id = principal.school_id_required
    query = select(Student).where(Student.school_id == school_id)
    if search:
        query = query.where(Student.display_name.ilike(f"%{search}%"))
    students = list(db.scalars(query.order_by(Student.display_name).limit(limit)).all())
    users = {
        u.id: u
        for u in db.scalars(select(User).where(User.id.in_([s.user_id for s in students]))).all()
    } if students else {}
    return [student_out(s, user=users.get(s.user_id)) for s in students]


@router.post("/students", status_code=status.HTTP_201_CREATED)
def create_student(payload: StudentCreate, request: Request, principal: TeacherOrAdmin, db: DbSession) -> dict:
    school_id = principal.school_id_required
    if db.scalar(select(User).where(User.email == str(payload.email).lower())):
        raise Conflict("An account with this email already exists")

    user = User(
        email=str(payload.email).lower(),
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=UserRole.STUDENT.value,
        preferred_language=payload.preferred_language,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(SchoolMember(school_id=school_id, user_id=user.id, role=UserRole.STUDENT.value))

    student = Student(
        school_id=school_id,
        user_id=user.id,
        display_name=(payload.display_name or payload.full_name).strip(),
        grade_level=payload.grade_level,
        preferred_language=payload.preferred_language,
        guardian_email=str(payload.guardian_email) if payload.guardian_email else None,
        consent_verified=payload.consent_granted,
    )
    db.add(student)
    db.flush()

    db.add(
        AccessibilityProfile(
            school_id=school_id,
            user_id=user.id,
            student_id=student.id,
            display_name="Default settings",
            is_default=True,
            language_code=payload.preferred_language,
        )
    )

    db.add(
        ConsentRecord(
            school_id=school_id,
            student_id=student.id,
            consent_type=ConsentType.GUARDIAN_DATA_PROCESSING.value,
            granted=payload.consent_granted,
            granted_by=str(payload.guardian_email) if payload.guardian_email else None,
            document_version="1.0",
        )
    )

    if payload.class_id:
        klass = db.get(SchoolClass, payload.class_id)
        if klass and klass.school_id == school_id:
            db.add(ClassEnrollment(school_id=school_id, class_id=klass.id, student_id=student.id))

    db.flush()
    audit.record(
        db,
        action="student.created",
        school_id=school_id,
        actor_id=principal.user_id,
        actor_email=principal.user.email,
        entity_type="student",
        entity_id=str(student.id),
        metadata={"consent_granted": payload.consent_granted},
        request=request,
    )
    return student_out(student, user=user)


@router.get("/students/{student_id}")
def get_student(student_id: uuid.UUID, principal: Principal, db: DbSession) -> dict:
    student = db.get(Student, student_id)
    if student is None or student.school_id != principal.school_id_required:
        raise NotFound("Student not found")
    if principal.role == UserRole.STUDENT.value and student.user_id != principal.user_id:
        raise Forbidden("You can only view your own learner record")
    user = db.get(User, student.user_id)
    return student_out(student, user=user)


@router.patch("/students/{student_id}")
def update_student(student_id: uuid.UUID, payload: StudentUpdate, principal: TeacherOrAdmin, db: DbSession) -> dict:
    student = db.get(Student, student_id)
    if student is None or student.school_id != principal.school_id_required:
        raise NotFound("Student not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(student, field, value)
    db.flush()
    return student_out(student)


@router.post("/students/{student_id}/consent", status_code=status.HTTP_201_CREATED)
def record_consent(student_id: uuid.UUID, payload: ConsentIn, request: Request, principal: TeacherOrAdmin, db: DbSession) -> dict:
    student = db.get(Student, student_id)
    if student is None or student.school_id != principal.school_id_required:
        raise NotFound("Student not found")
    record = db.scalar(
        select(ConsentRecord).where(
            ConsentRecord.student_id == student.id,
            ConsentRecord.consent_type == payload.consent_type,
            ConsentRecord.document_version == "1.0",
        )
    )
    from app.core.security import utcnow

    if record is None:
        record = ConsentRecord(
            school_id=principal.school_id_required,
            student_id=student.id,
            consent_type=payload.consent_type,
            granted=payload.granted,
            granted_by=payload.granted_by,
            document_version="1.0",
            notes=payload.notes,
        )
        db.add(record)
    else:
        record.granted = payload.granted
        record.granted_by = payload.granted_by
        record.notes = payload.notes
    record.granted_at = utcnow() if payload.granted else None
    if payload.consent_type == ConsentType.GUARDIAN_DATA_PROCESSING.value:
        student.consent_verified = payload.granted
    db.flush()
    audit.record(
        db,
        action="consent.recorded",
        school_id=principal.school_id_required,
        actor_id=principal.user_id,
        entity_type="consent",
        entity_id=str(record.id),
        metadata={"type": payload.consent_type, "granted": payload.granted},
        request=request,
    )
    return {
        "id": str(record.id),
        "consent_type": record.consent_type,
        "granted": record.granted,
        "granted_at": iso(record.granted_at),
    }


@router.get("/students/{student_id}/consent")
def list_consent(student_id: uuid.UUID, principal: Principal, db: DbSession) -> list[dict]:
    student = db.get(Student, student_id)
    if student is None or student.school_id != principal.school_id_required:
        raise NotFound("Student not found")
    rows = db.scalars(select(ConsentRecord).where(ConsentRecord.student_id == student_id)).all()
    return [
        {
            "id": str(r.id),
            "consent_type": r.consent_type,
            "granted": r.granted,
            "granted_by": r.granted_by,
            "granted_at": iso(r.granted_at),
            "document_version": r.document_version,
        }
        for r in rows
    ]


# ----------------------------------------------------------------------- staff
@router.get("/users")
def list_users(principal: AdminOnly, db: DbSession) -> list[dict]:
    rows = db.execute(
        select(User, SchoolMember)
        .join(SchoolMember, SchoolMember.user_id == User.id)
        .where(SchoolMember.school_id == principal.school_id_required)
        .order_by(User.full_name)
    ).all()
    return [{**user_out(u), "membership_role": m.role, "status": m.status} for u, m in rows]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_staff(payload: UserCreate, request: Request, principal: AdminOnly, db: DbSession) -> dict:
    school_id = principal.school_id_required
    if payload.role == UserRole.PLATFORM_ADMIN.value:  # type: ignore[comparison-overlap]
        raise Forbidden("Platform administrators cannot be created from a school")
    if db.scalar(select(User).where(User.email == str(payload.email).lower())):
        raise Conflict("An account with this email already exists")
    user = User(
        email=str(payload.email).lower(),
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        preferred_language=payload.preferred_language,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(SchoolMember(school_id=school_id, user_id=user.id, role=payload.role))
    db.flush()
    audit.record(
        db,
        action="user.created",
        school_id=school_id,
        actor_id=principal.user_id,
        entity_type="user",
        entity_id=str(user.id),
        metadata={"role": payload.role},
        request=request,
    )
    return user_out(user)


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, payload: UserUpdate, principal: AdminOnly, db: DbSession) -> dict:
    member = db.scalar(
        select(SchoolMember).where(
            SchoolMember.user_id == user_id, SchoolMember.school_id == principal.school_id_required
        )
    )
    if member is None:
        raise NotFound("User is not a member of this school")
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("User not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(user, field, value)
    db.flush()
    return user_out(user)


@router.get("/dashboard/student")
def student_dashboard(principal: StudentOnly, db: DbSession) -> dict:
    from app.models.learning import MasteryRecord, Submission
    from app.models.lesson import Lesson, LessonChunk
    from app.services import adaptive

    student = db.scalar(select(Student).where(Student.user_id == principal.user_id))
    if student is None:
        raise NotFound("No learner record is linked to this account")

    assignments = db.scalars(
        select(LessonAssignment).where(
            LessonAssignment.school_id == student.school_id,
            LessonAssignment.is_active.is_(True),
            or_(
                LessonAssignment.student_id == student.id,
                LessonAssignment.class_id.in_(
                    select(ClassEnrollment.class_id).where(ClassEnrollment.student_id == student.id)
                ),
            ),
        )
    ).all()

    lessons = []
    for assignment in assignments:
        lesson = db.get(Lesson, assignment.lesson_id)
        if lesson and lesson.status == "published":
            lessons.append(
                {
                    "lesson_id": str(lesson.id),
                    "title": lesson.title,
                    "subject": lesson.subject,
                    "grade_level": lesson.grade_level,
                    "source_language": lesson.source_language,
                    "due_date": assignment.due_date,
                    "status": lesson.status,
                }
            )

    mastery = list(
        db.scalars(
            select(MasteryRecord)
            .where(MasteryRecord.student_id == student.id)
            .order_by(MasteryRecord.updated_at.desc())
            .limit(10)
        ).all()
    )
    submissions = list(
        db.scalars(
            select(Submission)
            .where(Submission.student_id == student.id)
            .order_by(Submission.created_at.desc())
            .limit(10)
        ).all()
    )
    recommendations = adaptive.recommendations_for(db, student=student)

    return {
        "student": student_out(student, user=principal.user),
        "lessons": lessons,
        "mastery": [adaptive.mastery_dict(m) for m in mastery],
        "recent_submissions": [
            {
                "id": str(s.id),
                "assessment_id": str(s.assessment_id),
                "percentage": s.percentage,
                "status": s.status,
                "created_at": iso(s.created_at),
            }
            for s in submissions
        ],
        "recommendations": recommendations,
    }

