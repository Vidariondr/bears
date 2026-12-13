"""add final_tags_json and library_path to pending_imports

Accept now records the final tags it wrote and the library path it moved the file to, shown in
Recently handled. Existing rows get NULLs ("details not recorded").

Revision ID: c7a4d2e8f1b3
Revises: b5e1f0c2d9a7
Create Date: 2026-12-13 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'c7a4d2e8f1b3'
down_revision: Union[str, None] = 'b5e1f0c2d9a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('pending_imports') as batch_op:
        batch_op.add_column(sa.Column('final_tags_json', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('library_path', sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('pending_imports') as batch_op:
        batch_op.drop_column('library_path')
        batch_op.drop_column('final_tags_json')
