"""Platform administration, audit trail and honest capability reporting."""

from __future__ import annotations

import uuid

from app.core.db import owner_session
from app.core.security import hash_password
from app.models.base import UserRole
from app.models.identity import User
from tests.conftest import auth, create_teacher, generate_and_publish, register_school

PASSWORD = "PlatformPass#2026"


def _platform_admin(client) -> dict:
    email = "root@athena.example.org"
    with owner_session() as db:
        user = User(
            email=email,
            hashed_password=hash_password(PASSWORD),
            full_name="Platform Root",
            role=UserRole.PLATFORM_ADMIN.value,
            is_verified=True,
        )
        db.add(user)
        db.flush()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"token": login.json()["tokens"]["access_token"]}


def test_platform_admin_sees_every_school(client):
    school_a = register_school(client, "Alpha School")
    school_b = register_school(client, "Beta School")
    admin = _platform_admin(client)

    response = client.get("/api/v1/platform/schools", headers=auth(admin["token"]))
    assert response.status_code == 200
    names = {s["name"] for s in response.json()}
    assert {"Alpha School", "Beta School"} <= names
    assert len(names) >= 2


def test_school_admin_cannot_reach_platform_endpoints(client):
    school = register_school(client)
    for path in ("/api/v1/platform/schools", "/api/v1/platform/users", "/api/v1/platform/audit"):
        assert client.get(path, headers=auth(school["token"])).status_code == 403


def test_platform_overview_reports_real_numbers(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    generate_and_publish(client, teacher)
    admin = _platform_admin(client)

    body = client.get("/api/v1/platform/overview", headers=auth(admin["token"])).json()
    assert body["schools"] == 1
    assert body["lessons"]["published"] == 1
    assert body["students"] == 0
    assert "providers" in body["system"]


def test_audit_trail_records_privileged_actions(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    generate_and_publish(client, teacher)
    admin = _platform_admin(client)

    log = client.get("/api/v1/platform/audit", headers=auth(admin["token"])).json()
    actions = {entry["action"] for entry in log}
    assert "lesson.generation_requested" in actions
    assert "lesson.published" in actions

    # No direct identifiers leak into the audit metadata.
    for entry in log:
        metadata = entry.get("metadata") or {}
        assert "password" not in str(metadata).lower()


def test_ai_usage_is_measured_not_invented(client):
    school = register_school(client)
    teacher = create_teacher(client, school)

    before = client.get("/api/v1/ai/usage", headers=auth(teacher["token"])).json()
    assert before["jobs"] == 0

    generate_and_publish(client, teacher)

    after = client.get("/api/v1/ai/usage", headers=auth(teacher["token"])).json()
    assert after["jobs"] >= 1
    assert after["degraded_jobs"] >= 1
    assert any(entry["kind"] == "lesson_generation" for entry in after["by_kind"])


def test_provider_registry_reports_unconfigured_providers(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    body = client.get("/api/v1/ai/providers", headers=auth(teacher["token"])).json()
    providers = {p["key"]: p for p in body["providers"]}
    assert providers["openai"]["configured"] is False
    assert providers["offline-demo"]["configured"] is True
    assert providers["offline-demo"]["privacy_tier"] == "local"


def test_platform_can_manage_language_capabilities(client):
    from tests.conftest import seed_languages

    seed_languages()
    school = register_school(client)
    admin = _platform_admin(client)

    languages = client.get("/api/v1/platform/languages", headers=auth(admin["token"]))
    assert languages.status_code == 200
    assert len(languages.json()) >= 100

    updated = client.patch(
        "/api/v1/platform/languages/yo/capabilities/content_validation",
        json={
            "level": "level_3",
            "provider": "human-review",
            "quality_note": "Reviewed by two Yoruba science teachers.",
            "reviewer_count": 2,
        },
        headers=auth(admin["token"]),
    )
    assert updated.status_code == 200
    assert updated.json()["level"] == "level_3"


def test_system_health_reports_dependencies(client):
    admin = _platform_admin(client)
    health = client.get("/api/v1/platform/health", headers=auth(admin["token"]))
    assert health.status_code == 200
    body = health.json()
    assert body["database"] == "ok"
    assert body["environment"] == "test"
    assert body["rls_enabled"] is True
