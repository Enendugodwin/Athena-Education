"""Daily attendance register and school-scoped check-ins."""

from datetime import date

from tests.conftest import auth, create_class, create_student, create_teacher, register_school


def test_teacher_records_attendance_and_activity_is_separate(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    klass = create_class(client, teacher)
    enrolled = client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    assert enrolled.status_code == 201

    day = date.today().isoformat()
    before = client.get(
        f"/api/v1/attendance/classes/{klass['id']}?day={day}", headers=auth(teacher["token"])
    )
    assert before.status_code == 200, before.text
    assert before.json()["students"][0]["status"] is None

    saved = client.put(
        f"/api/v1/attendance/classes/{klass['id']}",
        json={
            "attendance_date": day,
            "entries": [{"student_id": student["student_id"], "status": "late"}],
        },
        headers=auth(teacher["token"]),
    )
    assert saved.status_code == 200, saved.text
    row = saved.json()["students"][0]
    assert row["status"] == "late"
    assert row["active_minutes_7d"] == 0
    assert row["submissions_7d"] == 0

    summary = client.get(f"/api/v1/attendance/summary?day={day}", headers=auth(teacher["token"]))
    assert summary.json()["counts"]["late"] == 1
    assert summary.json()["unmarked"] == 0

    cleared = client.put(
        f"/api/v1/attendance/classes/{klass['id']}",
        json={"attendance_date": day, "entries": [{"student_id": student["student_id"], "status": "not_recorded"}]},
        headers=auth(teacher["token"]),
    )
    assert cleared.json()["students"][0]["status"] is None
    assert client.get(f"/api/v1/attendance/summary?day={day}", headers=auth(teacher["token"])).json()["unmarked"] == 1


def test_teacher_cannot_take_attendance_for_another_teachers_class(client):
    school = register_school(client)
    teacher_a = create_teacher(client, school)
    teacher_b = create_teacher(client, school)
    klass = create_class(client, teacher_a)
    response = client.get(
        f"/api/v1/attendance/classes/{klass['id']}", headers=auth(teacher_b["token"])
    )
    assert response.status_code == 403
