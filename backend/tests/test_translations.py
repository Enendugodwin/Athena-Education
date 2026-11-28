"""Multilingual pipeline: registry, async translation, QA gates, human review."""

from __future__ import annotations

from tests.conftest import (
    auth,
    create_student,
    create_teacher,
    generate_and_publish,
    register_school,
    seed_languages,
)


def test_language_registry_has_100_plus_languages(client):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)

    response = client.get("/api/v1/languages", headers=auth(teacher["token"]))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 100, "the registry must cover at least 100 languages"
    codes = {language["code"] for language in body["languages"]}
    for priority in ("en", "yo", "ha", "ig", "pcm", "fr", "sw", "ar"):
        assert priority in codes


def test_capabilities_are_not_overstated(client):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)

    yoruba = client.get("/api/v1/languages/yo", headers=auth(teacher["token"])).json()
    assert yoruba["support_level"] in {"level_1", "level_2"}

    capabilities = {c["capability"]: c for c in yoruba["capabilities"]}
    # Declared and effective values are separate fields.
    assert capabilities["text_translation"]["declared_level"] == "level_1"
    assert "available_now" in capabilities["text_translation"]

    # No verified sign-language asset exists for Yoruba, so the level must be none.
    assert capabilities["sign_language"]["declared_level"] == "none"

    # With no TTS key configured the effective availability must say so.
    assert capabilities["text_to_speech"]["available_now"] is False


def test_translation_job_produces_reviewable_variant(client):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)
    lesson = generate_and_publish(client, teacher)

    response = client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/translations",
        json={"languages": ["yo", "fr"]},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 202, response.text

    job = client.get(f"/api/v1/ai/jobs/{response.json()['job_id']}", headers=auth(teacher["token"]))
    assert job.json()["status"] == "succeeded", job.json()

    translations = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/translations", headers=auth(teacher["token"])
    ).json()
    assert {t["language_code"] for t in translations} == {"yo", "fr"}
    for translation in translations:
        assert translation["status"] in {"needs_review", "machine_translated"}
        assert translation["completeness"] > 0
        assert translation["quality_report"]["counts"] is not None
        assert translation["degraded"] is True  # offline provider must be labelled


def test_translation_quality_flags_number_changes(client):
    """The QA gate is deterministic and catches altered numbers."""
    from app.services.translations import quality_check

    report = quality_check(
        source_segments=[{"key": "b1", "text": "A plant makes 6 units of oxygen."}],
        translated=[{"key": "b1", "text": "A plant makes 9 units of oxygen."}],
        glossary={},
    )
    assert report["counts"]["numbers"] == 1
    assert report["quality_score"] < 1.0


def test_translation_quality_detects_missing_and_glossary(client):
    from app.services.translations import quality_check

    report = quality_check(
        source_segments=[
            {"key": "title", "text": "Photosynthesis"},
            {"key": "b1", "text": "Chlorophyll captures light."},
        ],
        translated=[{"key": "title", "text": "Photosynthèse"}],
        glossary={"chlorophyll": "chlorophylle"},
    )
    assert report["counts"]["missing"] == 1
    assert report["completeness"] < 1.0


def test_teacher_can_correct_and_approve_translation(client):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school, language="fr")
    lesson = generate_and_publish(client, teacher)

    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/translations",
        json={"languages": ["fr"]},
        headers=auth(teacher["token"]),
    )
    translation = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/translations", headers=auth(teacher["token"])
    ).json()[0]

    corrected = client.patch(
        f"/api/v1/translations/{translation['id']}",
        json={
            "title": "La photosynthèse",
            "blocks": [
                {
                    "block_key": "01_explanation",
                    "block_type": "explanation",
                    "heading": "Explication",
                    "body": "Les plantes vertes fabriquent du glucose.",
                    "ordinal": 1,
                }
            ],
        },
        headers=auth(teacher["token"]),
    )
    assert corrected.status_code == 200
    assert corrected.json()["title"] == "La photosynthèse"

    approved = client.post(
        f"/api/v1/translations/{translation['id']}/review",
        json={"decision": "approved", "notes": "Checked", "checklist": {"terminology": True}},
        headers=auth(teacher["token"]),
    )
    assert approved.status_code == 200
    # The lesson is already published, so the approved variant goes live at once.
    assert approved.json()["status"] in {"approved", "published"}

    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    content = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/content?language=fr",
        headers=auth(student["token"]),
    )
    assert content.status_code == 200
    body = content.json()
    assert body["language"] == "fr"
    assert body["language_available"] is True
    assert body["fallback_used"] is False
    assert body["title"] == "La photosynthèse"


def test_unapproved_translation_falls_back_to_source_language(client):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school, language="ha")
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )

    body = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/content?language=ha",
        headers=auth(student["token"]),
    ).json()
    assert body["language_available"] is False
    assert body["fallback_used"] is True
    assert body["title"] == lesson.get("title", body["title"])


def test_auto_translate_follow_up_job_is_actually_dispatched(client):
    """A generation job that requests translations must queue work, not park it.

    The follow-up was previously submitted with dispatch disabled and nothing ever
    dispatched it, so translations sat in ``queued`` forever.
    """
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)

    response = client.post(
        "/api/v1/lessons/generate",
        json={
            "subject": "Science",
            "topic": "photosynthesis",
            "grade_level": "JSS 2",
            "objectives": ["Explain the process"],
            "language": "en",
            "auto_translate": ["yo"],
        },
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 202
    job = client.get(f"/api/v1/ai/jobs/{response.json()['job_id']}", headers=auth(teacher["token"]))
    assert job.json()["status"] == "succeeded"
    lesson_id = job.json()["result"]["lesson_id"]

    translations = client.get(
        f"/api/v1/lessons/{lesson_id}/translations", headers=auth(teacher["token"])
    ).json()
    assert translations, "the requested translation was never produced"
    assert translations[0]["language_code"] == "yo"

    follow_up = client.get(f"/api/v1/ai/jobs/{job.json()['result']['translation_job_id']}", headers=auth(teacher["token"]))
    assert follow_up.json()["status"] == "succeeded", follow_up.json()


def test_unknown_language_rejected(client):
    seed_languages()
    school = register_school(client)
    teacher = create_teacher(client, school)
    lesson = generate_and_publish(client, teacher)
    response = client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/translations",
        json={"languages": ["xx-not-real"]},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 404
