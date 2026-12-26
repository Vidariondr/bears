"""add library_spelling_dismissals

Spelled two ways (library-backlog 03): a group of artist spellings the user said are Not the
same artist, hidden until its set of spellings changes.

Revision ID: b8e4f2a6c1d3
Revises: a7d3e9c1f5b2
Create Date: 2026-12-26 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8e4f2a6c1d3"
down_revision: str | None = "a7d3e9c1f5b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "library_spelling_dismissals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("spellings", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", "spellings"),
    )


def downgrade() -> None:
    op.drop_table("library_spelling_dismissals")
