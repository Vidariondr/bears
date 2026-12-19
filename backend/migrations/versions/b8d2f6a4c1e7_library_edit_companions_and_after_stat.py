"""library edits: companions carried along, the file's size and mtime after the edit

`library_edits.carry_companions`: the edit takes each moving track's sidecars (`Title.lrc`) and,
when a whole folder moves, its Folder cover along (its Undo does the same).
`library_edit_files.companions`: those still to move with a Pending move, JSON [[src, dst,
kind], ...]. `after_size` / `after_mtime_ns`: the file as Bears left it, so Undo notices any
change made outside Bears since, not only a tag change. NULL for edits recorded before.

Revision ID: b8d2f6a4c1e7
Revises: a9e3c5d7f1b2
Create Date: 2026-12-19 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8d2f6a4c1e7"
down_revision: str | None = "a9e3c5d7f1b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("library_edits") as batch_op:
        batch_op.add_column(
            sa.Column("carry_companions", sa.Boolean(), nullable=False, server_default="0")
        )
    with op.batch_alter_table("library_edit_files") as batch_op:
        batch_op.add_column(sa.Column("companions", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("after_size", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("after_mtime_ns", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("library_edit_files") as batch_op:
        batch_op.drop_column("after_mtime_ns")
        batch_op.drop_column("after_size")
        batch_op.drop_column("companions")
    with op.batch_alter_table("library_edits") as batch_op:
        batch_op.drop_column("carry_companions")
