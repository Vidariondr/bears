"""add Discovery keys to download_requests

A Download request from Discovery has no Library target: it keeps the track's recording MBID and
its normalised artist + title, so every Playlist with the same track shows the request.

Revision ID: c8f4a2d6e9b1
Revises: b5e9c3a7d2f4
Create Date: 2026-12-22 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8f4a2d6e9b1"
down_revision: str | None = "b5e9c3a7d2f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("download_requests") as batch_op:
        batch_op.add_column(sa.Column("recording_id", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("match_key", sa.String(), nullable=True))
        batch_op.create_index("ix_download_requests_recording_id", ["recording_id"])
        batch_op.create_index("ix_download_requests_match_key", ["match_key"])


def downgrade() -> None:
    with op.batch_alter_table("download_requests") as batch_op:
        batch_op.drop_index("ix_download_requests_match_key")
        batch_op.drop_index("ix_download_requests_recording_id")
        batch_op.drop_column("match_key")
        batch_op.drop_column("recording_id")
