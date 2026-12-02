"""drop unique constraint on pending_imports.source_path

A path going "accepted"/"rejected"/"missing" is a terminal outcome for that *row*, not a
permanent claim on the path string — a re-download (or in testing, the same fixture file)
landing at the same path later must be importable as a new row. The unique index made that
impossible: watcher.poll_once's re-insert would hit a constraint violation (masked in practice
because the pre-fix dedup check already skipped the path before the insert was attempted).

Revision ID: a1b2c3d4e5f6
Revises: 95d33a205473
Create Date: 2026-12-02 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '95d33a205473'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index(op.f('ix_pending_imports_source_path'), table_name='pending_imports')
    op.create_index(
        op.f('ix_pending_imports_source_path'), 'pending_imports', ['source_path'], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_pending_imports_source_path'), table_name='pending_imports')
    op.create_index(
        op.f('ix_pending_imports_source_path'), 'pending_imports', ['source_path'], unique=True
    )
