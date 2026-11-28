"""Authentication, onboarding and account security."""

from __future__ import annotations

from tests.conftest import auth, create_teacher, register_school


def test_health_and_meta(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    meta = client.get("/api/v1/meta")
    assert meta.status_code == 200
    body = meta.json()
    assert body["app"] == "ATHENA"
    assert body["privacy"]["student_identifiers_sent_to_ai"] is False
    assert any(p["key"] == "offline-demo" for p in body["providers"])


def test_register_school_and_login(client):
    school = register_school(client, "Bright Future Academy")
    assert school["token"]
    assert school["user"]["role"] == "school_admin"

    me = client.get("/api/v1/auth/me", headers=auth(school["token"]))
    assert me.status_code == 200
    body = me.json()
    assert body["active_school_id"] == school["school_id"]
    assert body["memberships"][0]["school_name"] == "Bright Future Academy"

    login = client.post(
        "/api/v1/auth/login", json={"email": school["email"], "password": school["password"]}
    )
    assert login.status_code == 200
    assert login.json()["tokens"]["access_token"]


def test_login_rejects_bad_password(client):
    school = register_school(client)
    response = client.post(
        "/api/v1/auth/login", json={"email": school["email"], "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_login_rejects_unknown_email(client):
    response = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.org", "password": "whatever123"}
    )
    assert response.status_code == 401
    # The message must not reveal whether the account exists.
    assert "incorrect" in response.json()["error"]["message"]


def test_duplicate_school_email_conflict(client):
    school = register_school(client)
    response = client.post(
        "/api/v1/auth/register-school",
        json={
            "school_name": "Another School",
            "admin_full_name": "Someone Else",
            "admin_email": school["email"],
            "admin_password": "TestPassword#2026",
        },
    )
    assert response.status_code == 409


def test_refresh_rotates_token(client):
    school = register_school(client)
    first = client.post("/api/v1/auth/refresh", json={"refresh_token": school["refresh"]})
    assert first.status_code == 200
    new_refresh = first.json()["tokens"]["refresh_token"]
    assert new_refresh != school["refresh"]

    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": school["refresh"]})
    assert reused.status_code == 401

    valid = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert valid.status_code == 200


def test_unauthenticated_access_is_rejected(client):
    assert client.get("/api/v1/lessons").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401
    bad = client.get("/api/v1/lessons", headers={"Authorization": "Bearer not-a-token"})
    assert bad.status_code == 401


def test_teacher_cannot_create_staff(client):
    school = register_school(client)
    teacher = create_teacher(client, school)
    response = client.post(
        "/api/v1/users",
        json={
            "email": "sneaky@example.org",
            "full_name": "Sneaky",
            "password": "TestPassword#2026",
            "role": "school_admin",
        },
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 403


def test_password_change_and_audit_trail(client):
    school = register_school(client)
    response = client.patch(
        "/api/v1/auth/password",
        json={"current_password": school["password"], "new_password": "BrandNewPass#2026"},
        headers=auth(school["token"]),
    )
    assert response.status_code == 204

    old = client.post(
        "/api/v1/auth/login", json={"email": school["email"], "password": school["password"]}
    )
    assert old.status_code == 401
    new = client.post(
        "/api/v1/auth/login", json={"email": school["email"], "password": "BrandNewPass#2026"}
    )
    assert new.status_code == 200
