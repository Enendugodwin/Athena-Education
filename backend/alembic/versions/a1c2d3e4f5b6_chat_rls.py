"""Row Level Security for chat rooms and messages.

Revision ID: a1c2d3e4f5b6
Revises: 6eda25fe815e
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a1c2d3e4f5b6"
down_revision: str | None = "6eda25fe815e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = """
CREATE POLICY {table}_tenant_isolation ON {table}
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


def upgrade() -> None:
    for table in ("chat_rooms", "chat_messages"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(POLICY.format(table=table))
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON chat_rooms, chat_messages TO athena_app")


def downgrade() -> None:
    for table in ("chat_rooms", "chat_messages"):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
