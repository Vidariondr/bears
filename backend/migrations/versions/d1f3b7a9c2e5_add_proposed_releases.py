"""add Proposed Releases

What "Link all albums" found for each unlinked album, until the user confirms it or the album
changes.

Revision ID: d1f3b7a9c2e5
Revises: d2a6f4c8e1b7
Create Date: 2026-12-19 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d1f3b7a9c2e5"
down_revision: str | None = "d2a6f4c8e1b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "library_proposed_releases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("album_key", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("fingerprint", sa.String(), nullable=False),
        sa.Column("tried_at", sa.DateTime(), nullable=False),
        sa.Column("source", sa.String(), nullable=True),
        sa.Column("release_id", sa.String(), nullable=True),
        sa.Column("tracklist", sa.Text(), nullable=True),
        sa.Column("editions", sa.Integer(), nullable=True),
        sa.Column("missing_count", sa.Integer(), nullable=True),
        sa.Column("results", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("album_key"),
    )


def downgrade() -> None:
    op.drop_table("library_proposed_releases")
