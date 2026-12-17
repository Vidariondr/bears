"""add chosen_cover_source to pending_imports

Where an Incoming track's Chosen cover came from ("itunes", "embedded", "folder", ...). The image
itself is stored in Bears' data folder; NULL when there is no Chosen cover.

Revision ID: d4f8a1c6e2b9
Revises: c7a4d2e8f1b3
Create Date: 2026-12-16 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f8a1c6e2b9"
down_revision: str | None = "c7a4d2e8f1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.add_column(sa.Column("chosen_cover_source", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.drop_column("chosen_cover_source")
