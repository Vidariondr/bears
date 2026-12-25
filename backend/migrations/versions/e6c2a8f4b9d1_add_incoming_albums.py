"""add incoming_albums and pending_imports.incoming_album_id

Incoming albums (album-review 01): several Incoming tracks reviewed and accepted together. One
row per Incoming album: the import-folder folder it was grouped by (NULL when grouped by hand)
and the user's choices on it as a JSON object, so later choices add keys, not migrations. Each
member Incoming track names its album.

Revision ID: e6c2a8f4b9d1
Revises: d4b8e2f6a1c3
Create Date: 2026-12-25 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e6c2a8f4b9d1"
down_revision: str | None = "d4b8e2f6a1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "incoming_albums",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("folder", sa.String(), nullable=True),
        sa.Column("state_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_incoming_albums_folder", "incoming_albums", ["folder"])
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.add_column(sa.Column("incoming_album_id", sa.String(), nullable=True))
        batch_op.create_index("ix_pending_imports_incoming_album_id", ["incoming_album_id"])


def downgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.drop_index("ix_pending_imports_incoming_album_id")
        batch_op.drop_column("incoming_album_id")
    op.drop_index("ix_incoming_albums_folder", table_name="incoming_albums")
    op.drop_table("incoming_albums")
