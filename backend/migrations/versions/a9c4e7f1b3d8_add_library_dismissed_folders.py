"""add library_dismissed_folders

Dismissed folders (#48): Leftover folders the user took off the Library's list, by path
relative to the music folder. The library module's own table.

Revision ID: a9c4e7f1b3d8
Revises: c5a1f7e3b9d4
Create Date: 2027-01-01 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a9c4e7f1b3d8"
down_revision: str | None = "c5a1f7e3b9d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "library_dismissed_folders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("path"),
    )


def downgrade() -> None:
    op.drop_table("library_dismissed_folders")
