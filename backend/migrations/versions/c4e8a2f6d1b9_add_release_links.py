"""add Release links and cached tracklists

One Release link per Library album (from its files' tags, or picked by hand), the linked
Release's tracklist cached when the album is first opened, and each album's Release track and
Missing track counts. The next Library scan fills the links from tags.

Revision ID: c4e8a2f6d1b9
Revises: a7c2e9d4b1f6
Create Date: 2026-12-19 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4e8a2f6d1b9"
down_revision: str | None = "a7c2e9d4b1f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "library_release_links",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("album_key", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("release_id", sa.String(), nullable=False),
        sa.Column("origin", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("album_key"),
    )
    op.create_table(
        "library_release_tracklists",
        sa.Column("link_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("date", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=True),
        sa.Column("type", sa.String(), nullable=True),
        sa.Column("tracks", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["link_id"], ["library_release_links.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("link_id"),
    )
    with op.batch_alter_table("library_albums") as batch:
        batch.add_column(sa.Column("release_track_count", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("missing_count", sa.Integer(), nullable=True))
    # Existing tracks were read before links existed: a full rescan isn't needed, but the
    # next scan only links albums it rebuilds, so link every album named by a Release id now.
    op.execute(
        "INSERT INTO library_release_links (album_key, source, release_id, origin) "
        "SELECT key, 'musicbrainz', substr(key, 6), 'tags' FROM library_albums "
        "WHERE key LIKE 'mbid:%'"
    )


def downgrade() -> None:
    with op.batch_alter_table("library_albums") as batch:
        batch.drop_column("missing_count")
        batch.drop_column("release_track_count")
    op.drop_table("library_release_tracklists")
    op.drop_table("library_release_links")
