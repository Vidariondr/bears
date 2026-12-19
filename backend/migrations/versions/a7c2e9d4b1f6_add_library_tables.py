"""add the Library tables

Bears' own record of the music folder (`bears.core.library`): its tracks, its albums grouped like
Navidrome's album PID, and the last Library scan's summary. Filled by the first Library scan.

Revision ID: a7c2e9d4b1f6
Revises: f3a9d6b2c8e4
Create Date: 2026-12-19 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c2e9d4b1f6"
down_revision: str | None = "f3a9d6b2c8e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "library_tracks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("mtime_ns", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("artist", sa.String(), nullable=True),
        sa.Column("album", sa.String(), nullable=True),
        sa.Column("album_artist", sa.String(), nullable=True),
        sa.Column("track", sa.Integer(), nullable=True),
        sa.Column("disc", sa.Integer(), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("musicbrainz_trackid", sa.String(), nullable=True),
        sa.Column("musicbrainz_releasetrackid", sa.String(), nullable=True),
        sa.Column("musicbrainz_albumid", sa.String(), nullable=True),
        sa.Column("artists", sa.Text(), nullable=True),
        sa.Column("album_artists", sa.Text(), nullable=True),
        sa.Column("isrc", sa.String(), nullable=True),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("bitrate", sa.Integer(), nullable=True),
        sa.Column("length", sa.Float(), nullable=True),
        sa.Column("album_key", sa.String(), nullable=False),
        sa.Column("scanned_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("path"),
    )
    op.create_index("ix_library_tracks_album_key", "library_tracks", ["album_key"])
    op.create_table(
        "library_albums",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("album", sa.String(), nullable=True),
        sa.Column("album_artist", sa.String(), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("track_count", sa.Integer(), nullable=False),
        sa.Column("scattered", sa.Boolean(), nullable=False),
        sa.Column("scattered_folders", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
    )
    op.create_table(
        "library_scan_state",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("removed", sa.Integer(), nullable=False),
        sa.Column("changed", sa.Integer(), nullable=False),
        sa.Column("unreadable", sa.Integer(), nullable=False),
        sa.Column("unreadable_paths", sa.Text(), nullable=False),
        sa.Column("first_scan_done", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("library_scan_state")
    op.drop_table("library_albums")
    op.drop_index("ix_library_tracks_album_key", table_name="library_tracks")
    op.drop_table("library_tracks")
