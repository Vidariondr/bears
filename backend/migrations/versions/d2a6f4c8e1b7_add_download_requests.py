"""add Download requests

The Library asking for one track to be downloaded (a Redownload of a Library track, or a Missing
track of a linked album), fulfilled by the downloader through a `download.request` job.

Revision ID: d2a6f4c8e1b7
Revises: c4e8a2f6d1b9
Create Date: 2026-12-19 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2a6f4c8e1b7"
down_revision: str | None = "c4e8a2f6d1b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "download_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=True),
        sa.Column("album_key", sa.String(), nullable=True),
        sa.Column("release_track_id", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=True),
        sa.Column("import_path", sa.String(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_download_requests_track_id", "download_requests", ["track_id"])
    op.create_index("ix_download_requests_album_key", "download_requests", ["album_key"])
    op.create_index("ix_download_requests_import_path", "download_requests", ["import_path"])


def downgrade() -> None:
    op.drop_index("ix_download_requests_import_path", table_name="download_requests")
    op.drop_index("ix_download_requests_album_key", table_name="download_requests")
    op.drop_index("ix_download_requests_track_id", table_name="download_requests")
    op.drop_table("download_requests")
