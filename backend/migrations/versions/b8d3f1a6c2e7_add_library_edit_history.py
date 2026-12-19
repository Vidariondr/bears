"""add the Library edit history

Every applied Library edit (`bears.core.library_edits`) with each file's "before" and "after",
which Undo and Pending moves are built from.

Revision ID: b8d3f1a6c2e7
Revises: a7c2e9d4b1f6
Create Date: 2026-12-19 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8d3f1a6c2e7"
down_revision: str | None = "a7c2e9d4b1f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "library_edits",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("undone", sa.Boolean(), nullable=False),
        sa.Column("undo_of", sa.Integer(), nullable=True),
        sa.Column("folder_covers", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "library_edit_files",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("edit_id", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("before_tags", sa.Text(), nullable=False),
        sa.Column("after_tags", sa.Text(), nullable=False),
        sa.Column("before_path", sa.String(), nullable=False),
        sa.Column("after_path", sa.String(), nullable=False),
        sa.Column("move_to", sa.String(), nullable=True),
        sa.Column("before_size", sa.Integer(), nullable=False),
        sa.Column("before_mtime_ns", sa.Integer(), nullable=False),
        sa.Column("set_aside_audio", sa.String(), nullable=True),
        sa.Column("cover_changed", sa.Boolean(), nullable=False),
        sa.Column("set_aside_cover", sa.String(), nullable=True),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("note", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(["edit_id"], ["library_edits.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_library_edit_files_edit_id", "library_edit_files", ["edit_id"])
    op.create_index("ix_library_edit_files_track_id", "library_edit_files", ["track_id"])


def downgrade() -> None:
    op.drop_index("ix_library_edit_files_track_id", table_name="library_edit_files")
    op.drop_index("ix_library_edit_files_edit_id", table_name="library_edit_files")
    op.drop_table("library_edit_files")
    op.drop_table("library_edits")
