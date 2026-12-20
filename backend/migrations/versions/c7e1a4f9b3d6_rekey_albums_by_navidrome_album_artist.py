"""re-key albums by Navidrome's album artist

A file without an album artist tag is now grouped by its Separate album artists, else its first
track artist, as Navidrome does (Library retro ticket 01, `album_artist_name`). Every row's mtime
is reset so the next scan reads each file again and recomputes its album key; the scan moves a
re-keyed album's hand link with it (`settle_links`).

Revision ID: c7e1a4f9b3d6
Revises: e2c9a7b5d3f1
Create Date: 2026-12-20 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c7e1a4f9b3d6"
down_revision: str | None = "e2c9a7b5d3f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE library_tracks SET mtime_ns = -1")


def downgrade() -> None:
    op.execute("UPDATE library_tracks SET mtime_ns = -1")
