"""Tenant isolation: API surface *and* the database itself.

These tests connect as the runtime role (``athena_app``), which is not the table
owner, so Row Level Security is genuinely enforced rather than assumed.
"""

from __future__ import annotations

import uuid

from sqlalchemy import text

from app.core.db import session_scope
from tests.conftest import auth, create_student, create_teacher, generate_and_publish, register_school


def test_other_school_cannot_read_lesson(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_a = create_teacher(client, school_a)
    teacher_b = create_teacher(client, school_b)

    lesson = generate_and_publish(client, teacher_a)

    response = client.get(f"/api/v1/lessons/{lesson['lesson_id']}", headers=auth(teacher_b["token"]))
    assert response.status_code == 404

    content = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/content", headers=auth(teacher_b["token"])
    )
    assert content.status_code == 404


def test_other_school_cannot_read_student(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_b = create_teacher(client, school_b)
    student_a = create_student(client, school_a)

    response = client.get(f"/api/v1/students/{student_a['student_id']}", headers=auth(teacher_b["token"]))
    assert response.status_code == 404


def test_other_school_cannot_submit_on_foreign_assessment(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_a = create_teacher(client, school_a)
    student_b = create_student(client, school_b)
    lesson = generate_and_publish(client, teacher_a)
    detail = client.get(f"/api/v1/lessons/{lesson['lesson_id']}", headers=auth(teacher_a["token"])).json()
    assessment_id = detail["assessments"][0]["id"]

    response = client.post(
        f"/api/v1/assessments/{assessment_id}/submissions",
        json={"answers": {}},
        headers=auth(student_b["token"]),
    )
    assert response.status_code == 404


def test_modified_resource_id_is_not_an_escalation(client):
    """Changing an id in the URL must never cross a tenant boundary (IDOR)."""
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_a = create_teacher(client, school_a)
    teacher_b = create_teacher(client, school_b)
    lesson = generate_and_publish(client, teacher_a)

    for suffix in ("/versions", "/translations", "/assets", "/content"):
        response = client.get(
            f"/api/v1/lessons/{lesson['lesson_id']}{suffix}", headers=auth(teacher_b["token"])
        )
        assert response.status_code in {403, 404}, suffix

    # Guessing a random uuid must also fail closed.
    random_id = str(uuid.uuid4())
    assert client.get(f"/api/v1/lessons/{random_id}", headers=auth(teacher_a["token"])).status_code == 404


def test_rls_hides_rows_from_raw_sql(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_a = create_teacher(client, school_a)
    lesson = generate_and_publish(client, teacher_a)

    with session_scope(school_id=school_b["school_id"]) as db:
        visible = db.execute(text("SELECT count(*) FROM lessons")).scalar_one()
        assert visible == 0, "school B must not see school A's lessons at the SQL level"

    with session_scope(school_id=school_a["school_id"]) as db:
        visible = db.execute(text("SELECT count(*) FROM lessons")).scalar_one()
        assert visible == 1

    with session_scope(is_platform_admin=True) as db:
        assert db.execute(text("SELECT count(*) FROM lessons")).scalar_one() == 1


def test_rls_blocks_cross_tenant_write(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_a = create_teacher(client, school_a)
    lesson = generate_and_publish(client, teacher_a)

    with session_scope(school_id=school_b["school_id"]) as db:
        with db.begin_nested():
            try:
                db.execute(
                    text(
                        "UPDATE lessons SET title = 'hijacked' WHERE id = :id"
                    ),
                    {"id": lesson["lesson_id"]},
                )
            except Exception:
                pass
    with session_scope(school_id=school_a["school_id"]) as db:
        title = db.execute(
            text("SELECT title FROM lessons WHERE id = :id"), {"id": lesson["lesson_id"]}
        ).scalar_one()
        assert title != "hijacked"


def test_context_does_not_leak_between_sessions(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_a = create_teacher(client, school_a)
    generate_and_publish(client, teacher_a)

    for _ in range(3):
        with session_scope(school_id=school_b["school_id"]) as db:
            assert db.execute(text("SELECT count(*) FROM lessons")).scalar_one() == 0
        with session_scope(school_id=school_a["school_id"]) as db:
            assert db.execute(text("SELECT count(*) FROM lessons")).scalar_one() == 1


def test_no_context_sees_nothing(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    generate_and_publish(client, teacher)

    with session_scope() as db:
        assert db.execute(text("SELECT count(*) FROM lessons")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM students")).scalar_one() == 0
