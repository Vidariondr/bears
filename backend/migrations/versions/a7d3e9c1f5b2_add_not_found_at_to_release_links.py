"""add not_found_at to library_release_links

After each scan Bears fetches the tracklists of albums linked by their tags (library-backlog 05).
A Release its source says doesn't exist is recorded here, so it isn't asked for after every scan.

Revision ID: a7d3e9c1f5b2
Revises: e6c2a8f4b9d1
Create Date: 2026-12-26 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7d3e9c1f5b2"
down_revision: str | None = "e6c2a8f4b9d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("library_release_links") as batch_op:
        batch_op.add_column(sa.Column("not_found_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("library_release_links") as batch_op:
        batch_op.drop_column("not_found_at")
