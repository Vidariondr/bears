"""add download_request_id to pending_imports

The Download request an Incoming track's file answers (Library ticket 31): the watcher links it
when it notices the file, so the importer can offer a Replacement Candidate or a pinned Library
Candidate and close the request on Accept or Reject. NULL for an ordinary Incoming track.

Revision ID: a9e3c5d7f1b2
Revises: d2a6f4c8e1b7
Create Date: 2026-12-19 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a9e3c5d7f1b2"
down_revision: str | None = "d2a6f4c8e1b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.add_column(sa.Column("download_request_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.drop_column("download_request_id")
