"""add disc_total and album_comment to library_tracks

The layout template can name a multi-disc album's `Disc N` folder and the Release's comment
(library-backlog 04), so `TrackTags` reads the disc total and the MusicBrainz Album Comment, and
the Library keeps every TrackTags field. Every row's mtime is reset so the next scan reads each
file's tags again and fills them in.

Revision ID: c5a1f7e3b9d4
Revises: e6c2a8f4b9d1
Create Date: 2026-12-26 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5a1f7e3b9d4"
down_revision: str | None = "e6c2a8f4b9d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("library_tracks") as batch_op:
        batch_op.add_column(sa.Column("disc_total", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("album_comment", sa.String(), nullable=True))
    op.execute("UPDATE library_tracks SET mtime_ns = -1")


def downgrade() -> None:
    with op.batch_alter_table("library_tracks") as batch_op:
        batch_op.drop_column("album_comment")
        batch_op.drop_column("disc_total")
