"""add genre to library_tracks

The track modal edits genre (Library ticket 20), so the Library keeps each file's genres (a
JSON array, like the Separate artists; NULL: none). Every row's mtime is reset so the next scan
reads each file's tags again and fills it in.

Revision ID: e2c9a7b5d3f1
Revises: b8d2f6a4c1e7
Create Date: 2026-12-19 23:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e2c9a7b5d3f1"
down_revision: str | None = "b8d2f6a4c1e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("library_tracks") as batch_op:
        batch_op.add_column(sa.Column("genre", sa.Text(), nullable=True))
    op.execute("UPDATE library_tracks SET mtime_ns = -1")


def downgrade() -> None:
    with op.batch_alter_table("library_tracks") as batch_op:
        batch_op.drop_column("genre")
