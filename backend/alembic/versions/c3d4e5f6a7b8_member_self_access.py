"""Let a signed-in user read their own membership rows.

Needed by the login flow, which must discover a user's schools before a school
context exists. The policy grants access only to rows that belong to the
current ``app.current_user_id``; all other access remains tenant scoped.

Revision ID: c3d4e5f6a7b8
Revises: b7c1e0f2a9d4
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "b7c1e0f2a9d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP POLICY IF EXISTS school_members_tenant_isolation ON school_members")
    op.execute(
        """
        CREATE POLICY school_members_tenant_isolation ON school_members
        FOR ALL
        USING (
            COALESCE(current_setting('app.is_platform_admin', true), 'false') = 'true'
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        )
        WITH CHECK (
            COALESCE(current_setting('app.is_platform_admin', true), 'false') = 'true'
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS school_members_tenant_isolation ON school_members")
    op.execute(
        """
        CREATE POLICY school_members_tenant_isolation ON school_members
        FOR ALL
        USING (
            COALESCE(current_setting('app.is_platform_admin', true), 'false') = 'true'
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
        )
        WITH CHECK (
            COALESCE(current_setting('app.is_platform_admin', true), 'false') = 'true'
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
        )
        """
    )
