"""add Discovery Playlists

The ListenBrainz Playlists Discovery stores (Weekly Exploration, Weekly Jams, Daily Jams), each
with its tracks, kept until the user deletes them.

Revision ID: a4d8e2f6b1c3
Revises: c7e1a4f9b3d6
Create Date: 2026-12-22 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4d8e2f6b1c3"
down_revision: str | None = "c7e1a4f9b3d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "discovery_playlists",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mbid", sa.String(), nullable=False),
        sa.Column("series", sa.String(), nullable=False),
        sa.Column("date", sa.DateTime(), nullable=False),
        sa.Column("opened", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mbid"),
    )
    op.create_index("ix_discovery_playlists_series", "discovery_playlists", ["series"])
    op.create_table(
        "discovery_playlist_tracks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("playlist_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("artist", sa.String(), nullable=False),
        sa.Column("album", sa.String(), nullable=True),
        sa.Column("duration", sa.Integer(), nullable=True),
        sa.Column("recording_mbid", sa.String(), nullable=True),
        sa.Column("caa_release_mbid", sa.String(), nullable=True),
        sa.Column("caa_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["playlist_id"], ["discovery_playlists.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_discovery_playlist_tracks_playlist_id", "discovery_playlist_tracks", ["playlist_id"]
    )
    op.create_index(
        "ix_discovery_playlist_tracks_recording_mbid",
        "discovery_playlist_tracks",
        ["recording_mbid"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_discovery_playlist_tracks_recording_mbid", table_name="discovery_playlist_tracks"
    )
    op.drop_index(
        "ix_discovery_playlist_tracks_playlist_id", table_name="discovery_playlist_tracks"
    )
    op.drop_table("discovery_playlist_tracks")
    op.drop_index("ix_discovery_playlists_series", table_name="discovery_playlists")
    op.drop_table("discovery_playlists")
