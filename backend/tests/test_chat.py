"""Messaging: room visibility, permissions, moderation and isolation."""

from __future__ import annotations

import uuid

from tests.conftest import (
    auth,
    create_class,
    create_student,
    create_teacher,
    register_school,
)


def _class_room(client, teacher, class_id):
    response = client.post(f"/api/v1/chat/rooms/class/{class_id}", headers=auth(teacher["token"]))
    assert response.status_code in (201, 200), response.text
    return response.json()


def _direct_room(client, teacher, student_id):
    response = client.post(
        "/api/v1/chat/rooms/direct",
        json={"student_id": student_id},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_teacher_opens_class_room_and_student_joins_it(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school)
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )

    room = _class_room(client, teacher, klass["id"])
    assert room["kind"] == "class"
    assert room["class_id"] == klass["id"]

    rooms = client.get("/api/v1/chat/rooms", headers=auth(student["token"])).json()
    assert [r["id"] for r in rooms] == [room["id"]]

    sent = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Please read page 12 before tomorrow."},
        headers=auth(teacher["token"]),
    )
    assert sent.status_code == 201

    seen = client.get(f"/api/v1/chat/rooms/{room['id']}/messages", headers=auth(student["token"]))
    assert seen.status_code == 200
    assert seen.json()["messages"][0]["body"].startswith("Please read page 12")
    assert seen.json()["messages"][0]["sender_role"] == "teacher"


def test_student_can_reply_in_their_class_room(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school)
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    room = _class_room(client, teacher, klass["id"])

    reply = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "I do not understand question 3."},
        headers=auth(student["token"]),
    )
    assert reply.status_code == 201
    assert reply.json()["sender_role"] == "student"


def test_unenrolled_student_cannot_see_or_post(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    outsider = create_student(client, school)
    room = _class_room(client, teacher, klass["id"])

    assert client.get("/api/v1/chat/rooms", headers=auth(outsider["token"])).json() == []

    read = client.get(f"/api/v1/chat/rooms/{room['id']}/messages", headers=auth(outsider["token"]))
    assert read.status_code == 404

    post = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "hello"},
        headers=auth(outsider["token"]),
    )
    assert post.status_code == 404


def test_direct_room_is_teacher_to_one_learner(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school)
    other = create_student(client, school)
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )

    room = _direct_room(client, teacher, student["student_id"])
    assert room["kind"] == "direct"
    assert room["student_id"] == student["student_id"]

    # Idempotent: asking again returns the same conversation.
    again = _direct_room(client, teacher, student["student_id"])
    assert again["id"] == room["id"]

    client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Your re-teach is ready."},
        headers=auth(teacher["token"]),
    )

    visible_to_student = client.get("/api/v1/chat/rooms", headers=auth(student["token"])).json()
    assert any(r["id"] == room["id"] for r in visible_to_student)

    # Another learner in the same school must not see a private conversation.
    visible_to_other = client.get("/api/v1/chat/rooms", headers=auth(other["token"])).json()
    assert all(r["id"] != room["id"] for r in visible_to_other)
    denied = client.get(f"/api/v1/chat/rooms/{room['id']}/messages", headers=auth(other["token"]))
    assert denied.status_code == 404


def test_teacher_cannot_message_a_learner_they_do_not_teach(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    stranger = create_student(client, school)

    response = client.post(
        "/api/v1/chat/rooms/direct",
        json={"student_id": stranger["student_id"]},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 403


def test_learner_cannot_open_a_room_with_another_learner(client):
    school = register_school(client)
    a = create_student(client, school)
    b = create_student(client, school)

    response = client.post(
        "/api/v1/chat/rooms/direct",
        json={"student_id": b["student_id"]},
        headers=auth(a["token"]),
    )
    assert response.status_code == 403


def test_rooms_are_isolated_between_schools(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    teacher_a = create_teacher(client, school_a)
    teacher_b = create_teacher(client, school_b)
    klass_a = create_class(client, teacher_a)
    room = _class_room(client, teacher_a, klass_a["id"])

    listed = client.get("/api/v1/chat/rooms", headers=auth(teacher_b["token"])).json()
    assert listed == []

    assert client.get(f"/api/v1/chat/rooms/{room['id']}/messages", headers=auth(teacher_b["token"])).status_code == 404
    assert (
        client.post(
            f"/api/v1/chat/rooms/{room['id']}/messages",
            json={"body": "cross tenant"},
            headers=auth(teacher_b["token"]),
        ).status_code
        == 404
    )


def test_polling_cursor_only_returns_new_messages(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    room = _class_room(client, teacher, klass["id"])

    first = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "one"},
        headers=auth(teacher["token"]),
    ).json()
    second = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "two"},
        headers=auth(teacher["token"]),
    ).json()

    batch = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?after={first['id']}",
        headers=auth(teacher["token"]),
    ).json()
    assert [m["body"] for m in batch["messages"]] == ["two"]
    assert batch["cursor"] == second["id"]


def test_empty_and_oversized_messages_are_rejected(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    room = _class_room(client, teacher, klass["id"])

    assert (
        client.post(
            f"/api/v1/chat/rooms/{room['id']}/messages", json={"body": "   "}, headers=auth(teacher["token"])
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/chat/rooms/{room['id']}/messages",
            json={"body": "x" * 2001},
            headers=auth(teacher["token"]),
        ).status_code
        == 422
    )


def test_teacher_can_moderate_but_learner_cannot_remove_others_messages(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school)
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    room = _class_room(client, teacher, klass["id"])

    message = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "sent by the teacher"},
        headers=auth(teacher["token"]),
    ).json()

    blocked = client.delete(f"/api/v1/chat/messages/{message['id']}", headers=auth(student["token"]))
    assert blocked.status_code == 403

    removed = client.delete(f"/api/v1/chat/messages/{message['id']}", headers=auth(teacher["token"]))
    assert removed.status_code == 200

    after = client.get(f"/api/v1/chat/rooms/{room['id']}/messages", headers=auth(student["token"])).json()
    assert after["messages"][0]["body"] == "[message removed]"
    assert after["messages"][0]["deleted"] is True


def test_school_admin_sees_every_room_in_their_school(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    room = _class_room(client, teacher, klass["id"])

    rooms = client.get("/api/v1/chat/rooms", headers=auth(school["token"])).json()
    assert any(r["id"] == room["id"] for r in rooms)
