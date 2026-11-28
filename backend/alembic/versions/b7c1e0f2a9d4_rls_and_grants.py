"""Row Level Security and runtime privileges.

The API connects as ``athena_app``, which is *not* the table owner, so these
policies are always enforced. Ownership bypass means migrations and seeds (run
as ``athena``) are unaffected.

Revision ID: b7c1e0f2a9d4
Revises: fe68c441ce75
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b7c1e0f2a9d4"
down_revision: str | None = "fe68c441ce75"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_SETTING = "NULLIF(current_setting('app.current_school_id', true), '')::uuid"
ADMIN_SETTING = "COALESCE(current_setting('app.is_platform_admin', true), 'false') = 'true'"

TENANT_TABLES = [
    "school_members",
    "classes",
    "students",
    "class_enrollments",
    "consent_records",
    "accessibility_profiles",
    "aac_boards",
    "lessons",
    "lesson_versions",
    "content_blocks",
    "lesson_translations",
    "lesson_assets",
    "lesson_chunks",
    "lesson_assignments",
    "assessments",
    "assessment_items",
    "submissions",
    "mastery_records",
    "learning_sessions",
    "interventions",
    "inventory",
    "sustainability_events",
    "translation_reviews",
]

# Rows that may legitimately belong to no school (platform-wide records).
NULLABLE_TENANT_TABLES = ["sign_language_assets", "audit_logs", "ai_jobs"]

# A transfer is visible to the giving school and the receiving school.
DUAL_TENANT_TABLES = ["resource_transfers"]


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            FOR ALL
            USING ({ADMIN_SETTING} OR school_id = {TENANT_SETTING})
            WITH CHECK ({ADMIN_SETTING} OR school_id = {TENANT_SETTING})
            """
        )

    for table in NULLABLE_TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            FOR ALL
            USING ({ADMIN_SETTING} OR school_id IS NULL OR school_id = {TENANT_SETTING})
            WITH CHECK ({ADMIN_SETTING} OR school_id IS NULL OR school_id = {TENANT_SETTING})
            """
        )

    for table in DUAL_TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            FOR ALL
            USING (
                {ADMIN_SETTING}
                OR school_id = {TENANT_SETTING}
                OR to_school_id = {TENANT_SETTING}
            )
            WITH CHECK (
                {ADMIN_SETTING}
                OR school_id = {TENANT_SETTING}
                OR to_school_id = {TENANT_SETTING}
            )
            """
        )

    # ------------------------------------------------------------------ grants
    op.execute("GRANT USAGE ON SCHEMA public TO athena_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO athena_app"
    )
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO athena_app")
    op.execute(
        "DO $$ BEGIN EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO athena_app', current_user); END $$"
    )
    op.execute(
        "DO $$ BEGIN EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public "
        "GRANT USAGE, SELECT ON SEQUENCES TO athena_app', current_user); END $$"
    )


def downgrade() -> None:
    for table in TENANT_TABLES + NULLABLE_TENANT_TABLES + DUAL_TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM athena_app")
