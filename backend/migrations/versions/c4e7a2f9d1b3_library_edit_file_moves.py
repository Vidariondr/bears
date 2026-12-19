"""Library edits remember the non-track files they moved

Gather (Library ticket 25) moves sidecars and Folder covers with the tracks and deletes the
folders it leaves empty; its Undo needs both to put everything back.

Revision ID: c4e7a2f9d1b3
Revises: b8d3f1a6c2e7
Create Date: 2026-12-19 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4e7a2f9d1b3"
down_revision: str | None = "b8d3f1a6c2e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("library_edits") as batch:
        batch.add_column(sa.Column("file_moves", sa.Text(), nullable=False, server_default="[]"))
        batch.add_column(
            sa.Column("prune_folders", sa.Boolean(), nullable=False, server_default="0")
        )


def downgrade() -> None:
    with op.batch_alter_table("library_edits") as batch:
        batch.drop_column("prune_folders")
        batch.drop_column("file_moves")
