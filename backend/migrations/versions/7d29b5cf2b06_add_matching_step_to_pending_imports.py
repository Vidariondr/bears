"""add matching_step to pending_imports

The matching step currently running for an Incoming track (fingerprinting, AcoustID lookup,
iTunes/Deezer search, ...), shown as text in the review list. NULL once matching is done.

Revision ID: 7d29b5cf2b06
Revises: a1b2c3d4e5f6
Create Date: 2026-12-13 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = '7d29b5cf2b06'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('pending_imports') as batch_op:
        batch_op.add_column(sa.Column('matching_step', sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('pending_imports') as batch_op:
        batch_op.drop_column('matching_step')
