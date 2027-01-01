"""add outcome_kind to downloader_attempts

Only a Soulseek try uses up one of a Download request's 5; a peer that didn't answer in time is
asked once more at the end (#46). The attempt row says which its outcome was, so the counts
survive a restart. Soulseek attempts that ended before this counted as tries, and stay so.

Revision ID: e3b8d1f6a4c2
Revises: d3f8b2a6c1e9
Create Date: 2027-01-01 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e3b8d1f6a4c2"
down_revision: str | None = "d3f8b2a6c1e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("downloader_attempts") as batch_op:
        batch_op.add_column(sa.Column("outcome_kind", sa.String(), nullable=True))
    op.execute(
        "UPDATE downloader_attempts SET outcome_kind = 'try' "
        "WHERE source = 'soulseek' AND outcome IS NOT NULL"
    )


def downgrade() -> None:
    with op.batch_alter_table("downloader_attempts") as batch_op:
        batch_op.drop_column("outcome_kind")
