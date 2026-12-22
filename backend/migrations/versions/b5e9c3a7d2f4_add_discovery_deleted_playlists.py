"""add Discovery deleted Playlists

The MBIDs of the Playlists the user deleted, so a later check doesn't bring them back.

Revision ID: b5e9c3a7d2f4
Revises: a4d8e2f6b1c3
Create Date: 2026-12-22 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5e9c3a7d2f4"
down_revision: str | None = "a4d8e2f6b1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "discovery_deleted_playlists",
        sa.Column("mbid", sa.String(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("mbid"),
    )


def downgrade() -> None:
    op.drop_table("discovery_deleted_playlists")
