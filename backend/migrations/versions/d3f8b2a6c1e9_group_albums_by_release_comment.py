"""group albums by release comment

#24: albums without a MusicBrainz album id are grouped by their release comment too, as
Navidrome's album PID does (`albumversion`). An album keeps the comment it shows after its name
(`library_albums.album_comment`), and the Library is marked for regrouping: the next start
recomputes every track's album key from its stored tags (`bears.core.library.regroup`).

Revision ID: d3f8b2a6c1e9
Revises: a9c4e7f1b3d8
Create Date: 2027-01-01 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d3f8b2a6c1e9"
down_revision: str | None = "a9c4e7f1b3d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("library_albums") as batch:
        batch.add_column(sa.Column("album_comment", sa.String(), nullable=True))
    with op.batch_alter_table("library_scan_state") as batch:
        batch.add_column(
            sa.Column("regroup_pending", sa.Boolean(), server_default="0", nullable=False)
        )
    # Mark the Library for regrouping; a Library with tracks but no scan state yet (Bears'
    # own writes before a first scan) gets its row.
    op.execute("UPDATE library_scan_state SET regroup_pending = 1")
    op.execute(
        "INSERT INTO library_scan_state (id, added, removed, changed, unreadable, "
        "unreadable_paths, first_scan_done, regroup_pending) "
        "SELECT 1, 0, 0, 0, 0, '[]', 0, 1 "
        "WHERE NOT EXISTS (SELECT 1 FROM library_scan_state) "
        "AND EXISTS (SELECT 1 FROM library_tracks)"
    )


def downgrade() -> None:
    with op.batch_alter_table("library_scan_state") as batch:
        batch.drop_column("regroup_pending")
    with op.batch_alter_table("library_albums") as batch:
        batch.drop_column("album_comment")
