"""add rejected_path and handled_at to pending_imports

Reject now moves the file into the import folder's rejected area; rejected_path records where.
handled_at is when the Incoming track was accepted/rejected, for the Recently handled list.
Existing rows get NULLs ("details not recorded").

Revision ID: b5e1f0c2d9a7
Revises: 7d29b5cf2b06
Create Date: 2026-12-13 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'b5e1f0c2d9a7'
down_revision: Union[str, None] = '7d29b5cf2b06'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('pending_imports') as batch_op:
        batch_op.add_column(sa.Column('rejected_path', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('handled_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('pending_imports') as batch_op:
        batch_op.drop_column('handled_at')
        batch_op.drop_column('rejected_path')
