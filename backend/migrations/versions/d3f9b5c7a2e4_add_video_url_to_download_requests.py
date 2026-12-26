"""add video_url to download_requests

A YouTube link pasted on the Downloader page is a Download request for that video
(downloader-backlog 03); its watch URL tells whether the same video is already on its way.

Revision ID: d3f9b5c7a2e4
Revises: b8e4f2a6c1d3
Create Date: 2026-12-26 16:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d3f9b5c7a2e4"
down_revision: str | None = "b8e4f2a6c1d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("download_requests") as batch_op:
        batch_op.add_column(sa.Column("video_url", sa.String(), nullable=True))
        batch_op.create_index("ix_download_requests_video_url", ["video_url"])


def downgrade() -> None:
    with op.batch_alter_table("download_requests") as batch_op:
        batch_op.drop_index("ix_download_requests_video_url")
        batch_op.drop_column("video_url")
