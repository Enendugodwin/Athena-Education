"""Chat auto-translation: delivery in the reader's language, without lying.

The test suite runs with no model provider configured, so these tests assert the
*honest* behaviour on that path: the original is delivered and nothing is labelled
a translation. The translation path itself is exercised with a stubbed provider so
the plumbing is covered without reaching the network.
"""

from __future__ import annotations

import types

import pytest

from app.ai.orchestrator import Orchestrator
from tests.conftest import (
    auth,
    create_class,
    create_student,
    create_teacher,
    register_school,
    seed_languages,
)


def _room_with_learner(client, *, learner_language: str = "yo"):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school, language=learner_language)
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    room = client.post(f"/api/v1/chat/rooms/class/{klass['id']}", headers=auth(teacher["token"])).json()
    return school, teacher, student, room


def _fake_outcome(body: str, *, provider: str = "opencode"):
    return types.SimpleNamespace(
        data={"segments": [{"key": "body", "text": body}]},
        provider=provider,
        model="deepseek-v4.1-flash",
        degraded=provider == "offline-demo",
        is_model_output=provider != "offline-demo",
    )


@pytest.fixture
def stub_translation(monkeypatch):
    def _apply(body_for):
        def fake_translate(self, *, payload, **kwargs):
            return _fake_outcome(body_for(payload["target_language"]))

        monkeypatch.setattr(Orchestrator, "translate", fake_translate)

    return _apply


# --------------------------------------------------------------- honest path
def test_no_translation_is_claimed_without_a_model(client):
    school, teacher, student, room = _room_with_learner(client, learner_language="yo")

    posted = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Bring your science book tomorrow."},
        headers=auth(teacher["token"]),
    )
    assert posted.status_code == 201
    assert posted.json()["translated"] is False

    feed = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?language=yo", headers=auth(student["token"])
    ).json()
    message = feed["messages"][0]
    assert feed["language"] == "yo"
    assert message["translated"] is False
    assert message["body"] == "Bring your science book tomorrow."
    assert message["source_language"] == "en"
    assert message["available_languages"] == []


def test_identical_provider_output_is_not_stored_as_a_translation(client, stub_translation):
    # A provider that echoes the source text must not be presented as a translation.
    stub_translation(lambda code: "Bring your science book tomorrow.")
    school, teacher, student, room = _room_with_learner(client, learner_language="yo")

    client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Bring your science book tomorrow."},
        headers=auth(teacher["token"]),
    )

    message = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?language=yo", headers=auth(student["token"])
    ).json()["messages"][0]
    assert message["translated"] is False
    assert message["available_languages"] == []


# ------------------------------------------------------------ translation path
def test_learner_reads_the_message_in_their_language(client, stub_translation):
    stub_translation(lambda code: "Mú ìwé sáyẹ́nsì rẹ wá lọ́la." if code == "yo" else "x")
    school, teacher, student, room = _room_with_learner(client, learner_language="yo")

    client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Bring your science book tomorrow."},
        headers=auth(teacher["token"]),
    )

    message = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?language=yo", headers=auth(student["token"])
    ).json()["messages"][0]

    assert message["translated"] is True
    assert message["body"] == "Mú ìwé sáyẹ́nsì rẹ wá lọ́la."
    assert message["original_body"] == "Bring your science book tomorrow."
    assert message["source_language"] == "en"
    assert "yo" in message["available_languages"]


def test_translation_never_overwrites_the_original(client, stub_translation):
    stub_translation(lambda code: "Apportez votre livre de sciences." if code == "fr" else "x")
    school, teacher, student, room = _room_with_learner(client, learner_language="fr")

    client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Read page twelve."},
        headers=auth(teacher["token"]),
    )
    client.get(f"/api/v1/chat/rooms/{room['id']}/messages?language=fr", headers=auth(student["token"]))

    english = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?language=en", headers=auth(teacher["token"])
    ).json()["messages"][0]
    assert english["translated"] is False
    assert english["body"] == "Read page twelve."


def test_learner_message_is_translated_for_the_teacher(client, stub_translation):
    stub_translation(lambda code: "I do not understand." if code == "en" else "x")
    school, teacher, student, room = _room_with_learner(client, learner_language="yo")

    client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Mi ko ye mi.", "language_code": "yo"},
        headers=auth(student["token"]),
    )

    teacher_view = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?language=en", headers=auth(teacher["token"])
    ).json()["messages"][0]
    assert teacher_view["source_language"] == "yo"
    assert teacher_view["translated"] is True
    assert teacher_view["body"] == "I do not understand."
    assert teacher_view["original_body"] == "Mi ko ye mi."


def test_direct_room_translates_into_the_learners_language(client, stub_translation):
    stub_translation(lambda code: "Ọ dị mma." if code == "ig" else "x")
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school, language="ig")
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    room = client.post(
        "/api/v1/chat/rooms/direct",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    ).json()

    client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Well done on the re-teach."},
        headers=auth(teacher["token"]),
    )

    learner_view = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?language=ig", headers=auth(student["token"])
    ).json()["messages"][0]
    assert learner_view["translated"] is True
    assert learner_view["original_body"] == "Well done on the re-teach."


# ------------------------------------------------------------------ behaviour
def test_no_translation_when_everyone_shares_a_language(client):
    school, teacher, student, room = _room_with_learner(client, learner_language="en")

    client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Same language, no translation needed."},
        headers=auth(teacher["token"]),
    )

    message = client.get(
        f"/api/v1/chat/rooms/{room['id']}/messages?language=en", headers=auth(student["token"])
    ).json()["messages"][0]
    assert message["translated"] is False
    assert message["available_languages"] == []
    assert message["body"] == "Same language, no translation needed."


def test_translation_job_is_created_for_cross_language_messages(client):
    school, teacher, student, room = _room_with_learner(client, learner_language="ha")

    posted = client.post(
        f"/api/v1/chat/rooms/{room['id']}/messages",
        json={"body": "Tomorrow we will revise."},
        headers=auth(teacher["token"]),
    )
    assert posted.status_code == 201

    jobs = client.get("/api/v1/ai/jobs?kind=chat_translation", headers=auth(teacher["token"])).json()
    assert jobs, "a translation job should have been queued"
    assert jobs[0]["status"] == "succeeded"


def test_room_languages_reports_the_people_in_the_conversation(client):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)
    klass = create_class(client, teacher)
    student = create_student(client, school, language="sw")
    client.post(
        f"/api/v1/classes/{klass['id']}/enrollments",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    room = client.post(f"/api/v1/chat/rooms/class/{klass['id']}", headers=auth(teacher["token"])).json()

    languages = client.get(
        f"/api/v1/chat/languages?room_id={room['id']}", headers=auth(teacher["token"])
    ).json()
    assert "sw" in languages["languages"]
    assert "en" in languages["languages"]


def test_translation_does_not_leak_across_tenants(client):
    school, teacher, student, room = _room_with_learner(client, learner_language="yo")
    other_school = register_school(client, "Other School")
    outsider = create_teacher(client, other_school)

    assert (
        client.get(
            f"/api/v1/chat/rooms/{room['id']}/messages?language=yo", headers=auth(outsider["token"])
        ).status_code
        == 404
    )
