"""add chosen_cover_url to pending_imports

The link a Chosen cover was downloaded from (a Candidate's cover, a cover search result or a
pasted link), so the Change cover modal can mark the tile it came from. NULL for an embedded,
folder or uploaded Chosen cover, and when there is none.

Revision ID: e1b7c3f9a5d2
Revises: d4f8a1c6e2b9
Create Date: 2026-12-16 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e1b7c3f9a5d2"
down_revision: str | None = "d4f8a1c6e2b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.add_column(sa.Column("chosen_cover_url", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.drop_column("chosen_cover_url")
