"""Demonstration data.

Clearly labelled as demonstration content: it creates a small multi-school
network so every workflow (translation review, resource redistribution,
adaptive re-teach) can be exercised without inventing production statistics.
"""

from __future__ import annotations

import os

from sqlalchemy import select, text

from app.ai import offline_engine
from app.core.db import owner_session
from app.core.security import hash_password, invite_code
from app.models.base import (
    Capability,
    ConsentType,
    SupportLevel,
    TransferStatus,
    UserRole,
)
from app.models.identity import (
    ClassEnrollment,
    ConsentRecord,
    School,
    SchoolClass,
    SchoolMember,
    Student,
    User,
)
from app.models.language import Language, LanguageCapability, LanguageGlossary, SignLanguageAsset
from app.models.learning import AacBoard, AccessibilityProfile
from app.models.lesson import Lesson, LessonVersion
from app.models.resource import Inventory, Resource, ResourceTransfer
from app.seeds.languages_data import (
    ASR_GOOD,
    ASR_WEAK,
    GLOSSARY,
    LANGUAGES,
    REVIEWER_COUNTS,
    TTS_RELIABLE,
)

DEMO_PASSWORD = os.getenv("SEED_DEMO_PASSWORD", "AthenaDemo#2026")

CORE_SYMBOLS = [
    {"label": "I", "say": "I", "symbol": "ðŸ™‚", "category": "core", "color": "blue"},
    {"label": "want", "say": "I want", "symbol": "ðŸ¤²", "category": "core", "color": "blue"},
    {"label": "help", "say": "I need help", "symbol": "ðŸ†˜", "category": "core", "color": "red"},
    {"label": "yes", "say": "yes", "symbol": "âœ…", "category": "core", "color": "green"},
    {"label": "no", "say": "no", "symbol": "âŒ", "category": "core", "color": "red"},
    {"label": "finished", "say": "I am finished", "symbol": "ðŸ", "category": "core", "color": "green"},
    {"label": "again", "say": "again please", "symbol": "ðŸ”", "category": "core", "color": "blue"},
    {"label": "understand", "say": "I understand", "symbol": "ðŸ’¡", "category": "school", "color": "green"},
    {"label": "confused", "say": "I do not understand", "symbol": "ðŸ¤”", "category": "school", "color": "amber"},
    {"label": "read", "say": "please read it to me", "symbol": "ðŸ“–", "category": "school", "color": "blue"},
    {"label": "break", "say": "I need a break", "symbol": "â˜•", "category": "needs", "color": "amber"},
    {"label": "water", "say": "I want water", "symbol": "ðŸ’§", "category": "needs", "color": "blue"},
]


def _user(db, *, email: str, name: str, role: str, language: str = "en") -> User:
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        return existing
    user = User(
        email=email,
        hashed_password=hash_password(DEMO_PASSWORD),
        full_name=name,
        role=role,
        preferred_language=language,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    return user


def _school(db, *, name: str, slug: str, region: str, language: str = "en") -> School:
    existing = db.scalar(select(School).where(School.slug == slug))
    if existing:
        return existing
    school = School(
        name=name,
        slug=slug,
        country="Nigeria",
        region=region,
        timezone="Africa/Lagos",
        default_language=language,
        contact_email=f"office@{slug}.example.org",
    )
    db.add(school)
    db.flush()
    return school


def seed_languages(db) -> dict:
    created = 0
    for order, (code, name, native, bcp47, script, direction, region, speakers, priority) in enumerate(LANGUAGES):
        language = db.get(Language, code)
        if language is None:
            language = Language(
                code=code,
                name=name,
                native_name=native,
                bcp47=bcp47,
                script=script,
                direction=direction,
                region=region,
                speakers_millions=speakers,
                is_priority=priority,
                sort_order=0 if priority else 100 + order,
            )
            db.add(language)
            created += 1
        else:
            language.sort_order = 0 if priority else 100 + order
            language.is_priority = priority

    db.flush()

    reviewers = REVIEWER_COUNTS
    for code, *_ in LANGUAGES:
        existing = {
            row.capability
            for row in db.scalars(
                select(LanguageCapability).where(LanguageCapability.language_code == code)
            ).all()
        }
        rows = [
            (
                Capability.TEXT_TRANSLATION.value,
                SupportLevel.LEVEL_3.value if reviewers.get(code, 0) >= 2 else SupportLevel.LEVEL_1.value,
                "configured-mt",
                "Machine translation available; terminology controlled by the subject glossary.",
            ),
            (
                Capability.TEXT_TO_SPEECH.value,
                SupportLevel.LEVEL_2.value if code in TTS_RELIABLE else SupportLevel.NONE.value,
                "openai-tts" if code in TTS_RELIABLE else None,
                "Machine voice. Pronunciation has not been validated by a native speaker."
                if code in TTS_RELIABLE
                else "No speech synthesis available for this language.",
            ),
            (
                Capability.SPEECH_RECOGNITION.value,
                SupportLevel.LEVEL_2.value
                if code in ASR_GOOD
                else (SupportLevel.LEVEL_1.value if code in ASR_WEAK else SupportLevel.NONE.value),
                "openai-whisper" if code in ASR_GOOD or code in ASR_WEAK else None,
                "Transcription accuracy for this language has not been measured."
                if code in ASR_WEAK
                else None,
            ),
            (
                Capability.CONTENT_VALIDATION.value,
                SupportLevel.LEVEL_3.value
                if code in {"en", "fr", "sw"}
                else (
                    SupportLevel.LEVEL_1.value
                    if code in {"en", "fr", "sw", "ar", "yo", "ha", "ig", "pcm"}
                    else SupportLevel.NONE.value
                ),
                "human-review",
                "Subject content validated by onboarded native speakers."
                if code in {"en", "fr", "sw"}
                else "Glossary terms exist but the content has not been validated by a native speaker.",
            ),
            (
                Capability.SIGN_LANGUAGE.value,
                SupportLevel.NONE.value,
                None,
                "No verified sign-language resource yet. ATHENA never generates sign language.",
            ),
            (
                Capability.HUMAN_REVIEWERS.value,
                SupportLevel.LEVEL_2.value if reviewers.get(code, 0) else SupportLevel.NONE.value,
                "human-review",
                f"{reviewers.get(code, 0)} reviewer(s) onboarded." if reviewers.get(code, 0) else "No reviewer onboarded yet.",
            ),
        ]
        for capability, level, provider, note in rows:
            if capability in existing:
                continue
            db.add(
                LanguageCapability(
                    language_code=code,
                    capability=capability,
                    level=level,
                    provider=provider,
                    quality_note=note,
                    reviewer_count=reviewers.get(code, 0),
                )
            )

    for language_code, subject, term, translation in GLOSSARY:
        exists = db.scalar(
            select(LanguageGlossary).where(
                LanguageGlossary.language_code == language_code,
                LanguageGlossary.subject == subject,
                LanguageGlossary.term == term,
            )
        )
        if exists is None:
            db.add(
                LanguageGlossary(
                    language_code=language_code,
                    subject=subject,
                    term=term,
                    translation=translation,
                    approved=language_code in {"en", "fr", "sw"},
                )
            )

    db.flush()
    return {"languages_created": created, "total": len(LANGUAGES)}


def seed_sign_language(db) -> None:
    samples = [
        ("photosynthesis", "science", "en"),
        ("chlorophyll", "science", "en"),
        ("water cycle", "science", "en"),
    ]
    for term, subject, spoken in samples:
        exists = db.scalar(select(SignLanguageAsset).where(SignLanguageAsset.term == term))
        if exists is None:
            db.add(
                SignLanguageAsset(
                    school_id=None,
                    sign_language="nsg",
                    spoken_language_code=spoken,
                    term=term,
                    subject=subject,
                    status="pending_verification",
                    license_note="Awaiting a qualified Nigerian Sign Language reviewer.",
                )
            )
    db.flush()


def seed_schools(db) -> dict:
    greenfield = _school(db, name="Greenfield Academy", slug="greenfield", region="Lagos")
    riverside = _school(db, name="Riverside Secondary School", slug="riverside", region="Lagos")
    hilltop = _school(db, name="Hilltop College", slug="hilltop", region="Oyo")

    platform_admin = _user(
        db, email="platform@athena.example.org", name="Ada Platform", role=UserRole.PLATFORM_ADMIN.value
    )

    admin = _user(db, email="admin@greenfield.example.org", name="Ngozi Adeyemi", role=UserRole.SCHOOL_ADMIN.value)
    teacher = _user(db, email="teacher@greenfield.example.org", name="Tunde Balogun", role=UserRole.TEACHER.value)
    teacher2 = _user(db, email="teacher2@greenfield.example.org", name="Amaka Obi", role=UserRole.TEACHER.value)

    riverside_admin = _user(
        db, email="admin@riverside.example.org", name="Femi Ogunlesi", role=UserRole.SCHOOL_ADMIN.value
    )
    hilltop_admin = _user(
        db, email="admin@hilltop.example.org", name="Bisi Alabi", role=UserRole.SCHOOL_ADMIN.value
    )

    members = [
        (admin, greenfield, UserRole.SCHOOL_ADMIN.value),
        (teacher, greenfield, UserRole.TEACHER.value),
        (teacher2, greenfield, UserRole.TEACHER.value),
        (riverside_admin, riverside, UserRole.SCHOOL_ADMIN.value),
        (hilltop_admin, hilltop, UserRole.SCHOOL_ADMIN.value),
    ]
    for user, school, role in members:
        exists = db.scalar(
            select(SchoolMember).where(
                SchoolMember.school_id == school.id, SchoolMember.user_id == user.id
            )
        )
        if exists is None:
            db.add(SchoolMember(school_id=school.id, user_id=user.id, role=role))

    db.flush()

    students_spec = [
        ("student@greenfield.example.org", "Chidi Okonkwo", "JSS 2", "en", {
            "captions_enabled": True, "transcripts_enabled": True, "visual_notifications": True,
            "sign_language_code": "nsg", "preferred_format": "mixed",
        }, "deaf"),
        ("blind.learner@greenfield.example.org", "Zainab Musa", "JSS 2", "en", {
            "screen_reader_optimized": True, "high_contrast": True, "font_scale": 1.4,
            "audio_descriptions": True, "tts_output": True, "math_accessible": True,
            "keyboard_navigation": True, "preferred_format": "audio",
        }, "blind"),
        ("aac.learner@greenfield.example.org", "Emeka Nwosu", "JSS 2", "en", {
            "aac_enabled": True, "text_only_input": True, "tts_output": True,
            "extended_time": True, "keyboard_navigation": True,
        }, "nonspeaking"),
        ("multi.learner@greenfield.example.org", "Halima Bello", "JSS 2", "ha", {
            "screen_reader_optimized": True, "captions_enabled": True, "aac_enabled": True,
            "font_scale": 1.3, "high_contrast": True, "reduced_motion": True,
            "simplified_language": True, "extended_time": True, "preferred_pace": "slow",
        }, "multiple"),
        ("yoruba.learner@greenfield.example.org", "Tolu Adebayo", "JSS 2", "yo", {
            "captions_enabled": True,
        }, "language"),
    ]

    students: list[Student] = []
    for email, name, grade, language, prefs, kind in students_spec:
        user = _user(db, email=email, name=name, role=UserRole.STUDENT.value, language=language)
        exists = db.scalar(
            select(SchoolMember).where(
                SchoolMember.school_id == greenfield.id, SchoolMember.user_id == user.id
            )
        )
        if exists is None:
            db.add(SchoolMember(school_id=greenfield.id, user_id=user.id, role=UserRole.STUDENT.value))

        student = db.scalar(select(Student).where(Student.user_id == user.id))
        if student is None:
            student = Student(
                school_id=greenfield.id,
                user_id=user.id,
                display_name=name,
                grade_level=grade,
                preferred_language=language,
                guardian_email=f"guardian.{email}",
                consent_verified=True,
                external_ref=kind,
            )
            db.add(student)
            db.flush()
            db.add(
                ConsentRecord(
                    school_id=greenfield.id,
                    student_id=student.id,
                    consent_type=ConsentType.GUARDIAN_DATA_PROCESSING.value,
                    granted=True,
                    granted_by=f"guardian.{email}",
                    document_version="1.0",
                )
            )
        students.append(student)

        profile = db.scalar(
            select(AccessibilityProfile).where(
                AccessibilityProfile.user_id == user.id, AccessibilityProfile.is_default.is_(True)
            )
        )
        if profile is None:
            db.add(
                AccessibilityProfile(
                    school_id=greenfield.id,
                    user_id=user.id,
                    student_id=student.id,
                    display_name="My settings",
                    is_default=True,
                    language_code=language,
                    **prefs,
                )
            )

    db.flush()

    klass = db.scalar(select(SchoolClass).where(SchoolClass.school_id == greenfield.id))
    if klass is None:
        klass = SchoolClass(
            school_id=greenfield.id,
            name="JSS 2 Science",
            grade_level="JSS 2",
            subject_focus="Science",
            teacher_id=teacher.id,
            join_code=invite_code(),
            academic_year="2026/2027",
            capacity=45,
        )
        db.add(klass)
        db.flush()

    for student in students:
        exists = db.scalar(
            select(ClassEnrollment).where(
                ClassEnrollment.class_id == klass.id, ClassEnrollment.student_id == student.id
            )
        )
        if exists is None:
            db.add(ClassEnrollment(school_id=greenfield.id, class_id=klass.id, student_id=student.id))

    aac_student = next((s for s in students if s.external_ref == "nonspeaking"), None)
    if aac_student:
        board = db.scalar(select(AacBoard).where(AacBoard.owner_student_id == aac_student.id))
        if board is None:
            board = AacBoard(
                school_id=greenfield.id,
                name="Emeka's core board",
                language_code="en",
                owner_student_id=aac_student.id,
                is_shared=False,
                grid_columns=4,
                symbols=CORE_SYMBOLS,
                created_by=teacher.id,
            )
            db.add(board)
            db.flush()
            profile = db.scalar(
                select(AccessibilityProfile).where(AccessibilityProfile.student_id == aac_student.id)
            )
            if profile:
                profile.aac_board_id = board.id

    db.flush()
    return {
        "schools": [greenfield, riverside, hilltop],
        "platform_admin": platform_admin,
        "admin": admin,
        "teacher": teacher,
        "teacher2": teacher2,
        "students": students,
        "class": klass,
        "greenfield": greenfield,
        "riverside": riverside,
        "hilltop": hilltop,
    }


DEMO_LESSONS = [
    {
        "topic": "photosynthesis",
        "subject": "Science",
        "grade_level": "JSS 2",
        "objectives": [
            "State the word equation for photosynthesis.",
            "Explain the role of chlorophyll and stomata.",
            "Describe why photosynthesis matters for food chains.",
        ],
        "languages": ["yo", "fr", "ig", "ha"],
    },
    {
        "topic": "water cycle",
        "subject": "Science",
        "grade_level": "JSS 1",
        "objectives": [
            "Name the four stages of the water cycle.",
            "Explain how evaporation and condensation differ.",
        ],
        "languages": ["fr"],
    },
    {
        "topic": "fractions",
        "subject": "Mathematics",
        "grade_level": "JSS 1",
        "objectives": [
            "Identify numerator and denominator.",
            "Recognise equivalent fractions.",
        ],
        "languages": [],
    },
]


def seed_lessons(db, ctx) -> list:
    from app.services import assessments as assessment_service
    from app.services import lessons as lesson_service
    from app.services import translations as translation_service

    created = []
    for spec in DEMO_LESSONS:
        existing = db.scalar(
            select(LessonVersion).join(Lesson, Lesson.id == LessonVersion.lesson_id).where(
                Lesson.topic == spec["topic"],
                Lesson.school_id == ctx["greenfield"].id,
            )
        )
        if existing is not None:
            created.append(existing.lesson_id)
            continue

        generated = offline_engine.generate_lesson(
            {
                "subject": spec["subject"],
                "topic": spec["topic"],
                "grade_level": spec["grade_level"],
                "objectives": spec["objectives"],
                "duration_minutes": 40,
                "difficulty": "standard",
                "language": "en",
            }
        ).data
        data = dict(generated)
        data["duration_minutes"] = 40
        data["difficulty"] = "standard"

        lesson = lesson_service.create_lesson(
            db,
            school_id=ctx["greenfield"].id,
            created_by=ctx["teacher"].id,
            subject=spec["subject"],
            topic=spec["topic"],
            grade_level=spec["grade_level"],
            source_language="en",
            curriculum="NERDC Basic Education",
            origin="ai_generated",
            generation_meta={
                "provider": "offline-demo",
                "degraded": True,
                "note": "Seed content from the curated demonstration library.",
            },
            tags=[spec["subject"].lower()],
            data=data,
        )

        items = (generated.get("assessment") or {}).get("items") or []
        if items:
            seeded_assessment = assessment_service.create_assessment(
                db,
                school_id=ctx["greenfield"].id,
                created_by=ctx["teacher"].id,
                title=f"{lesson.title} - check your understanding",
                topic=lesson.topic,
                subject=lesson.subject,
                items=items,
                lesson=lesson,
                language_code="en",
                instructions="Answer every question. You can use a keyboard, a symbol board, or select an option.",
            )
            # Curated demo content is pre-reviewed; user-created assessments still start as drafts.
            seeded_assessment.status = "published"

        version = db.get(LessonVersion, lesson.current_version_id)
        lesson_service.approve(db, lesson=lesson, version=version, approver_id=ctx["teacher"].id)
        lesson_service.publish(db, lesson=lesson, version=version, publisher_id=ctx["teacher"].id)

        if spec["languages"]:
            results = translation_service.translate_version(
                db,
                lesson=lesson,
                version=version,
                languages=spec["languages"],
                actor_id=ctx["teacher"].id,
            )
            for translation in results:
                # Only a real model produces a translation that may be approved.
                # The offline engine substitutes glossary terms and leaves the rest
                # in the source language; approving that would hand learners a
                # hybrid they cannot read. It stays in the review queue instead.
                if translation.provider != "offline-demo":
                    translation_service.review_translation(
                        db,
                        translation=translation,
                        reviewer_id=ctx["teacher"].id,
                        decision="approved",
                        notes="Reviewed against the subject glossary during seed setup.",
                        checklist={"terminology": True, "numbers": True, "completeness": True},
                    )

        lesson_service.assign(
            db, lesson=lesson, assigned_by=ctx["teacher"].id, class_id=ctx["class"].id
        )
        created.append(lesson.id)

    db.flush()
    return created


RESOURCE_CATALOGUE = [
    ("Basic Science for JSS 2", "textbook", "Science", "JSS 2", 12.5, 6.4),
    ("Basic Science for JSS 1", "textbook", "Science", "JSS 1", 12.0, 6.1),
    ("New General Mathematics JSS 1", "textbook", "Mathematics", "JSS 1", 11.0, 5.8),
    ("New General Mathematics JSS 2", "textbook", "Mathematics", "JSS 2", 11.5, 5.9),
    ("Microscope (school grade)", "equipment", "Science", None, 1800.0, 42.0),
    ("Geometry set", "equipment", "Mathematics", None, 3.5, 0.9),
    ("Tablet (10 inch, learning)", "device", None, None, 140.0, 28.0),
    ("Solar reading lamp", "device", None, None, 22.0, 9.5),
]


def seed_resources(db, ctx) -> dict:
    resources: dict[str, Resource] = {}
    for name, category, subject, grade, value, weight in RESOURCE_CATALOGUE:
        resource = db.scalar(select(Resource).where(Resource.name == name))
        if resource is None:
            resource = Resource(
                name=name,
                category=category,
                subject=subject,
                grade_level=grade,
                unit="copy" if category == "textbook" else "unit",
                unit_value_usd=value,
                unit_weight_kg=weight,
                co2e_per_unit_kg=round(weight * 1.8, 2),
                description="Demonstration catalogue item.",
            )
            db.add(resource)
            db.flush()
        resources[name] = resource

    plan = {
        ctx["greenfield"].id: {
            "Basic Science for JSS 2": (18, 60),
            "Basic Science for JSS 1": (40, 40),
            "New General Mathematics JSS 1": (12, 50),
            "New General Mathematics JSS 2": (45, 30),
            "Microscope (school grade)": (2, 12),
            "Geometry set": (30, 45),
            "Tablet (10 inch, learning)": (4, 20),
            "Solar reading lamp": (6, 25),
        },
        ctx["riverside"].id: {
            "Basic Science for JSS 2": (95, 25),
            "Basic Science for JSS 1": (60, 20),
            "New General Mathematics JSS 1": (70, 20),
            "New General Mathematics JSS 2": (30, 15),
            "Microscope (school grade)": (14, 4),
            "Geometry set": (110, 20),
            "Tablet (10 inch, learning)": (40, 10),
            "Solar reading lamp": (55, 10),
        },
        ctx["hilltop"].id: {
            "Basic Science for JSS 2": (8, 40),
            "Basic Science for JSS 1": (20, 25),
            "New General Mathematics JSS 1": (35, 18),
            "New General Mathematics JSS 2": (12, 30),
            "Microscope (school grade)": (1, 9),
            "Geometry set": (5, 30),
            "Tablet (10 inch, learning)": (2, 15),
            "Solar reading lamp": (3, 12),
        },
    }

    for school_id, lines in plan.items():
        for name, (quantity, needed) in lines.items():
            resource = resources[name]
            existing = db.scalar(
                select(Inventory).where(
                    Inventory.school_id == school_id,
                    Inventory.resource_id == resource.id,
                    Inventory.condition == "good",
                )
            )
            if existing is None:
                db.add(
                    Inventory(
                        school_id=school_id,
                        resource_id=resource.id,
                        quantity=quantity,
                        needed_quantity=needed,
                        condition="good",
                        location="Main store",
                        reorder_level=max(2, needed // 5),
                        priority=1 if needed > quantity else 2,
                        notes="Demonstration stock count.",
                    )
                )
    db.flush()
    return resources


def seed_transfer(db, ctx, resources) -> None:
    existing = db.scalar(
        select(ResourceTransfer).where(
            ResourceTransfer.from_school_id == ctx["riverside"].id,
            ResourceTransfer.to_school_id == ctx["greenfield"].id,
        )
    )
    if existing is not None:
        return
    resource = resources["Basic Science for JSS 2"]
    db.add(
        ResourceTransfer(
            school_id=ctx["riverside"].id,
            resource_id=resource.id,
            from_school_id=ctx["riverside"].id,
            to_school_id=ctx["greenfield"].id,
            quantity=20,
            status=TransferStatus.RECOMMENDED.value,
            priority=1,
            distance_km=15.0,
            match_score=0.87,
            match_factors={"coverage": 0.33, "proximity": 0.93, "condition": 0.85, "urgency": 1.0},
            rationale="Riverside holds 95 copies against a need of 25; Greenfield holds 18 against a need of 60.",
            recommended_by="engine",
        )
    )
    db.flush()


def run(reset: bool = False) -> dict:
    with owner_session() as db:
        if reset:
            db.execute(
                text(
                    "TRUNCATE sustainability_events, resource_transfers, inventory, resources, "
                    "lesson_chunks, lesson_assets, lesson_assignments, lesson_translations, "
                    "content_blocks, lesson_versions, lessons, assessment_items, assessments, "
                    "submissions, mastery_records, interventions, learning_sessions, aac_boards, "
                    "accessibility_profiles, consent_records, class_enrollments, classes, students, "
                    "school_members, refresh_tokens, audit_logs, ai_jobs, translation_reviews, "
                    "language_glossaries, language_capabilities, sign_language_assets, "
                    "ai_providers, prompt_versions, users, schools, language_catalog CASCADE"
                )
            )

        languages = seed_languages(db)
        seed_sign_language(db)
        ctx = seed_schools(db)
        lesson_ids = seed_lessons(db, ctx)
        resources = seed_resources(db, ctx)
        seed_transfer(db, ctx, resources)

        return {
            "languages": languages,
            "school": ctx["greenfield"].name,
            "lessons": len(lesson_ids),
            "resources": len(resources),
            "demo_password": DEMO_PASSWORD,
            "accounts": [
                "platform@athena.example.org",
                "admin@greenfield.example.org",
                "teacher@greenfield.example.org",
                "teacher2@greenfield.example.org",
                "admin@riverside.example.org",
                "admin@hilltop.example.org",
                "student@greenfield.example.org",
                "blind.learner@greenfield.example.org",
                "aac.learner@greenfield.example.org",
                "multi.learner@greenfield.example.org",
                "yoruba.learner@greenfield.example.org",
            ],
        }


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Seed ATHENA demonstration data")
    parser.add_argument("--reset", action="store_true", help="Truncate before seeding")
    args = parser.parse_args()
    print(json.dumps(run(reset=args.reset), indent=2, default=str))

