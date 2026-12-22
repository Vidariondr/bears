"""add the downloader's tables

The downloader's own rows: one per Download request it runs (state, source, current attempt,
progress, YouTube options), one per attempt at a file, one per Unverified download.

Revision ID: d4b8e2f6a1c3
Revises: c8f4a2d6e9b1
Create Date: 2026-12-22 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4b8e2f6a1c3"
down_revision: str | None = "c8f4a2d6e9b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "downloader_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("download_request_id", sa.Integer(), nullable=False),
        sa.Column("artist", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("album", sa.String(), nullable=True),
        sa.Column("duration", sa.Float(), nullable=True),
        sa.Column("recording_id", sa.String(), nullable=True),
        sa.Column("origin", sa.String(), nullable=False),
        sa.Column("album_key", sa.String(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("source_index", sa.Integer(), nullable=False),
        sa.Column("current_attempt_id", sa.Integer(), nullable=True),
        sa.Column("bytes_done", sa.BigInteger(), nullable=True),
        sa.Column("progress", sa.Float(), nullable=True),
        sa.Column("speed", sa.Float(), nullable=True),
        sa.Column("progressed_at", sa.DateTime(), nullable=True),
        sa.Column("youtube_options", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("download_request_id"),
    )
    op.create_index("ix_downloader_requests_album_key", "downloader_requests", ["album_key"])
    op.create_index("ix_downloader_requests_state", "downloader_requests", ["state"])
    op.create_index("ix_downloader_requests_finished_at", "downloader_requests", ["finished_at"])
    op.create_table(
        "downloader_attempts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("peer", sa.String(), nullable=True),
        sa.Column("file", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=True),
        sa.Column("quality", sa.String(), nullable=True),
        sa.Column("transfer_id", sa.String(), nullable=True),
        sa.Column("folder", sa.String(), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["request_id"], ["downloader_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_downloader_attempts_request_id", "downloader_attempts", ["request_id"])
    op.create_table(
        "downloader_unverified",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=True),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("file_name", sa.String(), nullable=False),
        sa.Column("quality", sa.String(), nullable=True),
        sa.Column("peer", sa.String(), nullable=True),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("heard_as", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["request_id"], ["downloader_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_downloader_unverified_request_id", "downloader_unverified", ["request_id"])


def downgrade() -> None:
    op.drop_index("ix_downloader_unverified_request_id", table_name="downloader_unverified")
    op.drop_table("downloader_unverified")
    op.drop_index("ix_downloader_attempts_request_id", table_name="downloader_attempts")
    op.drop_table("downloader_attempts")
    op.drop_index("ix_downloader_requests_finished_at", table_name="downloader_requests")
    op.drop_index("ix_downloader_requests_state", table_name="downloader_requests")
    op.drop_index("ix_downloader_requests_album_key", table_name="downloader_requests")
    op.drop_table("downloader_requests")
