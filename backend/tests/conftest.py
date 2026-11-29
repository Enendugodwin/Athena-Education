"""Test fixtures.

The suite runs against a real PostgreSQL database (``athena_test``) created from
the real Alembic migrations, with the API connected as the RLS-enforced
``athena_app`` role. That is the only way to prove tenant isolation actually
works, so no SQLite shortcut is used.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

TEST_DB = "athena_test"
OWNER_URL = f"postgresql+psycopg://athena:athena_pw@localhost:5432/{TEST_DB}"
APP_URL = f"postgresql+psycopg://athena_app:athena_app_pw@localhost:5432/{TEST_DB}"

os.environ["ENVIRONMENT"] = "test"
os.environ["DEBUG"] = "false"
os.environ["DATABASE_URL"] = APP_URL
os.environ["DATABASE_OWNER_URL"] = OWNER_URL
os.environ["JWT_SECRET"] = "test-only-secret-not-used-in-production"
os.environ["JOB_BACKEND"] = "sync"
os.environ["AI_MODE"] = "offline"
os.environ["RLS_ENABLED"] = "true"
os.environ["RATE_LIMIT_REQUESTS"] = "100000"
os.environ["STORAGE_LOCAL_ROOT"] = str(BACKEND / "var" / "test-uploads")

# Web image search is disabled: no test may depend on Wikimedia being reachable.
os.environ["IMAGE_SOURCE"] = "none"

# Tests must never reach a paid or external provider. The suite runs entirely on
# the deterministic offline engine and the lexical hashing embedder.
for _provider_key in (
    "OPENCODE_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GOOGLE_API_KEY",
    "DEEPSEEK_API_KEY",
    "OLLAMA_BASE_URL",
    "IMAGE_API_KEY",
):
    os.environ[_provider_key] = ""

import psycopg  # noqa: E402
import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402

from alembic import command  # noqa: E402


def _ensure_database() -> None:
    with psycopg.connect(
        "host=localhost port=5432 user=athena password=athena_pw dbname=postgres", autocommit=True
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,))
            if cur.fetchone() is None:
                cur.execute(f'CREATE DATABASE "{TEST_DB}" OWNER athena ENCODING \'UTF8\'')


def _migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", OWNER_URL)
    os.environ["ALEMBIC_DATABASE_URL"] = OWNER_URL
    command.upgrade(cfg, "head")


_ensure_database()
_migrate()

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import owner_session  # noqa: E402
from app.main import app  # noqa: E402

TABLES = [
    "analyst_queries",
    "indicator_insights",
    "education_observations",
    "indicator_catalog",
    "country_catalog",
    "dataset_registry",
    "sustainability_events",
    "resource_transfers",
    "inventory",
    "resources",
    "lesson_chunks",
    "lesson_assets",
    "lesson_assignments",
    "lesson_translations",
    "content_blocks",
    "lesson_versions",
    "lessons",
    "assessment_items",
    "assessments",
    "submissions",
    "mastery_records",
    "interventions",
    "learning_sessions",
    "aac_boards",
    "accessibility_profiles",
    "consent_records",
    "class_enrollments",
    "classes",
    "students",
    "school_members",
    "refresh_tokens",
    "audit_logs",
    "ai_jobs",
    "translation_reviews",
    "language_glossaries",
    "language_capabilities",
    "sign_language_assets",
    "ai_providers",
    "prompt_versions",
    "users",
    "schools",
    "language_catalog",
]


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_database():
    """Each test starts from an empty schema (languages are re-seeded on demand)."""
    with owner_session() as db:
        db.execute(text(f"TRUNCATE {', '.join(TABLES)} CASCADE"))
    yield


@pytest.fixture
def db():
    with owner_session() as session:
        yield session


# --------------------------------------------------------------------- helpers
def register_school(client: TestClient, name: str = "Test School") -> dict:
    payload = {
        "school_name": name,
        "country": "Nigeria",
        "admin_full_name": f"{name} Admin",
        "admin_email": f"admin@{uuid.uuid4().hex[:8]}.athena-demo.com",
        "admin_password": "TestPassword#2026",
    }
    response = client.post("/api/v1/auth/register-school", json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    return {
        "token": body["tokens"]["access_token"],
        "refresh": body["tokens"]["refresh_token"],
        "school_id": body["school_id"],
        "email": payload["admin_email"],
        "password": payload["admin_password"],
        "user": body["user"],
    }


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def create_teacher(client: TestClient, school: dict, email: str | None = None) -> dict:
    email = email or f"teacher@{uuid.uuid4().hex[:8]}.athena-demo.com"
    response = client.post(
        "/api/v1/users",
        json={
            "email": email,
            "full_name": "Test Teacher",
            "password": "TestPassword#2026",
            "role": "teacher",
            "preferred_language": "en",
        },
        headers=auth(school["token"]),
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "TestPassword#2026"}
    )
    assert login.status_code == 200, login.text
    return {"token": login.json()["tokens"]["access_token"], "email": email, "id": response.json()["id"]}


def create_student(client: TestClient, school: dict, email: str | None = None, language: str = "en") -> dict:
    email = email or f"student@{uuid.uuid4().hex[:8]}.athena-demo.com"
    response = client.post(
        "/api/v1/students",
        json={
            "full_name": "Test Learner",
            "email": email,
            "password": "TestPassword#2026",
            "grade_level": "JSS 2",
            "preferred_language": language,
            "guardian_email": f"guardian.{email}",
            "consent_granted": True,
        },
        headers=auth(school["token"]),
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "TestPassword#2026"}
    )
    assert login.status_code == 200, login.text
    return {
        "token": login.json()["tokens"]["access_token"],
        "email": email,
        "student_id": response.json()["id"],
        "user_id": response.json()["user_id"],
    }


def seed_languages() -> None:
    from app.seeds.seed import seed_languages as _seed

    with owner_session() as session:
        _seed(session)


def create_class(client: TestClient, teacher: dict) -> dict:
    response = client.post(
        "/api/v1/classes",
        json={"name": "JSS 2 Science", "grade_level": "JSS 2", "subject_focus": "Science"},
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 201, response.text
    return response.json()


def generate_and_publish(client: TestClient, teacher: dict, topic: str = "photosynthesis") -> dict:
    response = client.post(
        "/api/v1/lessons/generate",
        json={
            "subject": "Science",
            "topic": topic,
            "grade_level": "JSS 2",
            "objectives": ["Explain the process", "Apply it to a real plant"],
            "duration_minutes": 40,
            "difficulty": "standard",
            "language": "en",
        },
        headers=auth(teacher["token"]),
    )
    assert response.status_code == 202, response.text
    job = response.json()
    detail = client.get(f"/api/v1/ai/jobs/{job['job_id']}", headers=auth(teacher["token"]))
    assert detail.status_code == 200
    assert detail.json()["status"] == "succeeded", detail.json()
    lesson_id = detail.json()["result"]["lesson_id"]

    approve = client.post(f"/api/v1/lessons/{lesson_id}/approve", headers=auth(teacher["token"]))
    assert approve.status_code == 200, approve.text
    publish = client.post(f"/api/v1/lessons/{lesson_id}/publish", headers=auth(teacher["token"]))
    assert publish.status_code == 200, publish.text
    lesson_detail = client.get(f"/api/v1/lessons/{lesson_id}", headers=auth(teacher["token"])).json()
    for assessment in lesson_detail.get("assessments", []):
        sent = client.post(
            f"/api/v1/assessments/{assessment['id']}/submit-review", headers=auth(teacher["token"])
        )
        assert sent.status_code == 200, sent.text
        reviewed = client.post(
            f"/api/v1/assessments/{assessment['id']}/review",
            json={"decision": "approved"},
            headers=auth(teacher["token"]),
        )
        assert reviewed.status_code == 200, reviewed.text
        published = client.post(
            f"/api/v1/assessments/{assessment['id']}/publish", headers=auth(teacher["token"])
        )
        assert published.status_code == 200, published.text
    return {"lesson_id": lesson_id, "job": detail.json()}

