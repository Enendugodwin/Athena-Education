"""Assessments, grading, mastery, adaptivity, AAC and offline sync."""

from __future__ import annotations

from tests.conftest import (
    auth,
    create_student,
    create_teacher,
    generate_and_publish,
    register_school,
)


def _assessment_for(client, teacher, lesson_id):
    detail = client.get(f"/api/v1/lessons/{lesson_id}", headers=auth(teacher["token"])).json()
    assessment_id = detail["assessments"][0]["id"]
    full = client.get(f"/api/v1/assessments/{assessment_id}", headers=auth(teacher["token"])).json()
    return assessment_id, full


def _wrong_answers(items):
    answers = {}
    for item in items:
        correct = (item.get("correct_answer") or {}).get("value")
        options = item.get("options") or []
        if item["item_type"] == "short_answer":
            answers[str(item["id"])] = "I do not know"
        elif options:
            pick = next((o for o in options if o != correct), options[0])
            answers[str(item["id"])] = pick
        else:
            answers[str(item["id"])] = "wrong"
    return answers


def _right_answers(items):
    answers = {}
    for item in items:
        correct = (item.get("correct_answer") or {})
        if item["item_type"] == "short_answer":
            answers[str(item["id"])] = " ".join(correct.get("keywords", []))
        else:
            answers[str(item["id"])] = correct.get("value") or ""
    return answers


def test_student_view_hides_answer_key(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    assessment_id, _ = _assessment_for(client, teacher, lesson["lesson_id"])

    as_student = client.get(f"/api/v1/assessments/{assessment_id}", headers=auth(student["token"]))
    assert as_student.status_code == 200
    for item in as_student.json()["items"]:
        assert "correct_answer" not in item
        assert "explanation" not in item

    as_teacher = client.get(f"/api/v1/assessments/{assessment_id}", headers=auth(teacher["token"]))
    assert all("correct_answer" in item for item in as_teacher.json()["items"])


def test_teacher_can_create_an_assessment_manually(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    lesson = generate_and_publish(client, teacher)

    response = client.post(
        "/api/v1/assessments",
        json={
            "lesson_id": lesson["lesson_id"],
            "title": "Manual check",
            "topic": "photosynthesis",
            "subject": "Science",
            "language_code": "en",
            "difficulty": "standard",
            "duration_minutes": 15,
            "items": [
                {
                    "item_type": "multiple_choice",
                    "prompt": "Which gas is released?",
                    "options": ["Oxygen", "Nitrogen"],
                    "correct_answer": {"value": "Oxygen"},
                    "explanation": "Oxygen is released.",
                    "topic_tag": "outputs",
                },
                {
                    "item_type": "short_answer",
                    "prompt": "Name the green pigment.",
                    "correct_answer": {"keywords": ["chlorophyll"]},
                    "topic_tag": "chlorophyll",
                },
            ],
        },
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert len(body["items"]) == 2
    assert body["items"][0]["correct_answer"]["value"] == "Oxygen"
    assert body["status"] == "draft"

    # The learner view of the same assessment must not include answers.
    student = create_student(client, school)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    hidden = client.get(f"/api/v1/assessments/{body['id']}", headers=auth(student["token"]))
    assert hidden.status_code == 404, "draft assessments must not be available to learners"

    submitted = client.post(f"/api/v1/assessments/{body['id']}/submit-review", headers=auth(teacher["token"]))
    assert submitted.status_code == 200
    approved = client.post(
        f"/api/v1/assessments/{body['id']}/review",
        json={"decision": "approved", "notes": "Answer key checked."},
        headers=auth(teacher["token"]),
    )
    assert approved.json()["status"] == "approved"
    published = client.post(f"/api/v1/assessments/{body['id']}/publish", headers=auth(teacher["token"]))
    assert published.json()["status"] == "published"

    as_student = client.get(f"/api/v1/assessments/{body['id']}", headers=auth(student["token"]))
    assert as_student.status_code == 200
    assert all("correct_answer" not in item for item in as_student.json()["items"])


def test_rubric_partial_credit_and_repeat_quality_weight_are_visible(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    created = client.post(
        "/api/v1/assessments",
        json={
            "title": "Short answer rubric",
            "topic": "photosynthesis",
            "subject": "Science",
            "quality_weight": 0.5,
            "items": [{
                "item_type": "short_answer",
                "prompt": "Explain how plants make food.",
                "points": 3,
                "accepted_answers": ["Plants use light to make glucose"],
                "partial_credit_policy": "proportional",
                "rubric": [
                    {"description": "Names chlorophyll", "points": 1, "keywords": ["chlorophyll"]},
                    {"description": "Explains light energy", "points": 2, "keywords": ["light energy"]},
                ],
            }],
        },
        headers=auth(teacher["token"]),
    )
    assessment_id = created.json()["id"]
    assert created.json()["status"] == "draft"
    client.post(f"/api/v1/assessments/{assessment_id}/submit-review", headers=auth(teacher["token"]))
    client.post(
        f"/api/v1/assessments/{assessment_id}/review",
        json={"decision": "approved"},
        headers=auth(teacher["token"]),
    )
    client.post(f"/api/v1/assessments/{assessment_id}/publish", headers=auth(teacher["token"]))

    for _ in range(2):
        result = client.post(
            f"/api/v1/assessments/{assessment_id}/submissions",
            json={"answers": {created.json()["items"][0]["id"]: "chlorophyll"}},
            headers=auth(student["token"]),
        )
        assert result.status_code == 201, result.text
        assert result.json()["submission"]["item_results"][0]["awarded"] == 1

    mastery = client.get(
        f"/api/v1/students/{student['student_id']}/mastery", headers=auth(teacher["token"])
    ).json()["records"][0]
    assert mastery["attempts"] == 2
    assert mastery["history"][0]["assessment_quality_weight"] == 0.5
    assert mastery["history"][1]["effective_alpha"] < mastery["history"][0]["effective_alpha"]


def test_grading_and_mastery_update(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    assessment_id, assessment = _assessment_for(client, teacher, lesson["lesson_id"])

    submission = client.post(
        f"/api/v1/assessments/{assessment_id}/submissions",
        json={"answers": _right_answers(assessment["items"]), "input_mode": "keyboard"},
        headers=auth(student["token"]),
    )
    assert submission.status_code == 201, submission.text
    body = submission.json()
    assert body["submission"]["percentage"] >= 60
    assert body["submission"]["status"] == "graded"
    assert body["submission"]["item_results"]
    assert body["mastery"], "mastery records are created from item results"

    mastery = client.get("/api/v1/mastery", headers=auth(student["token"]))
    assert mastery.status_code == 200
    records = mastery.json()["records"]
    assert records
    assert records[0]["level"] in {"foundational", "guided", "advanced"}


def test_low_score_triggers_reteach_recommendation_and_intervention(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    assessment_id, assessment = _assessment_for(client, teacher, lesson["lesson_id"])

    submission = client.post(
        f"/api/v1/assessments/{assessment_id}/submissions",
        json={"answers": _wrong_answers(assessment["items"]), "input_mode": "keyboard"},
        headers=auth(student["token"]),
    )
    assert submission.status_code == 201
    body = submission.json()
    assert body["submission"]["percentage"] == 0

    levels = {m["level"] for m in body["mastery"]}
    assert levels == {"foundational"}
    kinds = {r["kind"] for r in body["recommendations"]}
    assert "reteach" in kinds

    interventions = client.get("/api/v1/interventions", headers=auth(teacher["token"])).json()
    assert interventions
    assert interventions[0]["status"] == "open"
    assert "foundational threshold" in interventions[0]["rationale"]

    # The teacher generates a simpler explanation for that learner.
    simplify = client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/simplify",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    assert simplify.status_code == 202
    job = client.get(f"/api/v1/ai/jobs/{simplify.json()['job_id']}", headers=auth(teacher["token"]))
    assert job.json()["status"] == "succeeded", job.json()

    versions = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/versions", headers=auth(teacher["token"])
    ).json()
    assert any(v["difficulty"] == "foundational" for v in versions)

    interventions = client.get("/api/v1/interventions", headers=auth(teacher["token"])).json()
    assert interventions[0]["status"] == "actioned"


def test_mastery_improves_after_repeat_attempt(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    assessment_id, assessment = _assessment_for(client, teacher, lesson["lesson_id"])

    first = client.post(
        f"/api/v1/assessments/{assessment_id}/submissions",
        json={"answers": _wrong_answers(assessment["items"])},
        headers=auth(student["token"]),
    ).json()
    low = first["mastery"][0]["mastery_score"]

    second = client.post(
        f"/api/v1/assessments/{assessment_id}/submissions",
        json={"answers": _right_answers(assessment["items"])},
        headers=auth(student["token"]),
    ).json()
    high = second["mastery"][0]["mastery_score"]

    assert high > low
    assert second["mastery"][0]["trend"] == "improving"


def test_offline_submission_sync_is_idempotent(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )
    assessment_id, assessment = _assessment_for(client, teacher, lesson["lesson_id"])

    client_id = "offline-abc-123"
    first = client.post(
        f"/api/v1/assessments/{assessment_id}/submissions",
        json={
            "answers": _right_answers(assessment["items"]),
            "client_submission_id": client_id,
            "offline_created_at": "2026-11-01T09:00:00Z",
        },
        headers=auth(student["token"]),
    )
    assert first.status_code == 201
    submission_id = first.json()["submission"]["id"]

    replay = client.post(
        "/api/v1/submissions/sync",
        json=[
            {
                "answers": _right_answers(assessment["items"]),
                "client_submission_id": client_id,
                "offline_created_at": "2026-11-01T09:00:00Z",
                "accessibility_snapshot": {"assessment_id": assessment_id},
            }
        ],
        headers=auth(student["token"]),
    )
    assert replay.status_code == 200
    assert replay.json()["accepted"][0]["submission_id"] == submission_id

    submissions = client.get(
        f"/api/v1/assessments/{assessment_id}/submissions", headers=auth(teacher["token"])
    ).json()
    assert len(submissions) == 1, "the replay must not create a duplicate"


def test_multiple_accessibility_preferences_persist_together(client):
    school = register_school(client)
    student = create_student(client, school)

    payload = {
        "screen_reader_optimized": True,
        "high_contrast": True,
        "font_scale": 1.5,
        "captions_enabled": True,
        "transcripts_enabled": True,
        "aac_enabled": True,
        "text_only_input": True,
        "tts_output": True,
        "voice_input_enabled": True,
        "keyboard_navigation": True,
        "reduced_motion": True,
        "extended_time": True,
        "simplified_language": True,
        "display_name": "Exam mode",
        "language_code": "en",
    }
    saved = client.put("/api/v1/me/accessibility", json=payload, headers=auth(student["token"]))
    assert saved.status_code == 200, saved.text
    body = saved.json()
    for key, value in payload.items():
        assert body[key] == value, key

    fetched = client.get("/api/v1/me/accessibility", headers=auth(student["token"]))
    assert fetched.json()["screen_reader_optimized"] is True
    assert fetched.json()["captions_enabled"] is True
    assert fetched.json()["aac_enabled"] is True
    assert fetched.json()["voice_input_enabled"] is True


def test_aac_board_template_and_learner_completion(client):
    school = register_school(client)
    student = create_student(client, school)

    board = client.post("/api/v1/aac-boards/template", headers=auth(student["token"]))
    assert board.status_code == 201
    assert len(board.json()["symbols"]) >= 8
    labels = {s["label"] for s in board.json()["symbols"]}
    assert {"help", "yes", "no"} <= labels

    profile = client.get("/api/v1/me/accessibility", headers=auth(student["token"])).json()
    assert profile["aac_enabled"] is True
    assert profile["aac_board_id"] == board.json()["id"]

    capabilities = client.get("/api/v1/accessibility/capabilities", headers=auth(student["token"]))
    assert capabilities.status_code == 200
    assert capabilities.json()["aac_boards_available"] is True
    assert "never presents generated motion" in capabilities.json()["sign_language_note"]


def test_captions_and_transcript_can_be_generated(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    lesson = generate_and_publish(client, teacher)

    response = client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/captions",
        json={"language": "en"},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 202
    job = client.get(f"/api/v1/ai/jobs/{response.json()['job_id']}", headers=auth(teacher["token"]))
    assert job.json()["status"] == "succeeded"

    assets = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/assets?kind=captions",
        headers=auth(teacher["token"]),
    ).json()
    assert assets
    assert assets[0]["mime_type"] == "text/vtt"
    assert "WEBVTT" in assets[0]["transcript"]


def test_audio_generation_reports_missing_provider_honestly(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    lesson = generate_and_publish(client, teacher)

    response = client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/audio",
        json={"language": "en"},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 202
    job = client.get(f"/api/v1/ai/jobs/{response.json()['job_id']}", headers=auth(teacher["token"]))
    body = job.json()
    assert body["status"] == "failed"
    assert body["error_code"] == "provider_unavailable"
    assert "browser" in body["hint"].lower() or "browser" in (body["error_message"] or "").lower()


def test_offline_bundle_contains_lesson_and_assessment(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )

    bundle = client.get(
        f"/api/v1/lessons/{lesson['lesson_id']}/offline-bundle", headers=auth(student["token"])
    )
    assert bundle.status_code == 200
    body = bundle.json()
    assert body["lesson"]["blocks"]
    assert body["assessments"]
    for assessment in body["assessments"]:
        for item in assessment["items"]:
            assert "correct_answer" not in item
    assert body["offline"]["store_as"] == "athena.lessons"


def test_learning_session_reports_progress(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    student = create_student(client, school)
    lesson = generate_and_publish(client, teacher)
    client.post(
        f"/api/v1/lessons/{lesson['lesson_id']}/assign",
        json={"student_id": student["student_id"]},
        headers=auth(teacher["token"]),
    )

    started = client.post(
        "/api/v1/learning-sessions",
        json={"lesson_id": lesson["lesson_id"], "mode": "audio", "language_code": "en"},
        headers=auth(student["token"]),
    )
    assert started.status_code == 201
    session_id = started.json()["id"]

    updated = client.patch(
        f"/api/v1/learning-sessions/{session_id}",
        json={"seconds_active": 420, "blocks_viewed": ["01_introduction"], "events": [{"type": "play"}]},
        headers=auth(student["token"]),
    )
    assert updated.status_code == 200
    assert updated.json()["seconds_active"] == 420

    sessions = client.get("/api/v1/me/sessions", headers=auth(student["token"])).json()
    assert sessions[0]["mode"] == "audio"
