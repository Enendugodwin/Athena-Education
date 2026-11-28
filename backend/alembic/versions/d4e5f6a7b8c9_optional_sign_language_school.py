"""Sign-language assets may belong to the shared library (no school owner).

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4e5f6a7b8c9"
down_revision: str | None = "c3d4e5f6a7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "sign_language_assets", "school_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True
    )


def downgrade() -> None:
    op.execute("UPDATE sign_language_assets SET school_id = (SELECT id FROM schools LIMIT 1) WHERE school_id IS NULL")
    op.alter_column(
        "sign_language_assets", "school_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False
    )
