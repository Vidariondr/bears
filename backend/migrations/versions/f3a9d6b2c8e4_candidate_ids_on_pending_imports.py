"""stable Candidate ids on pending_imports

Every stored Candidate gets an `id`, and the stored choice names it (`chosen_candidate_id`)
instead of a position in the list (`chosen_index`), so Candidates can be added and re-sorted
without the choice shifting. A `chosen_index` becomes the id of the Candidate at that position,
NULL when out of range.

Revision ID: f3a9d6b2c8e4
Revises: e1b7c3f9a5d2
Create Date: 2026-12-19 12:00:00.000000

"""

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a9d6b2c8e4"
down_revision: str | None = "e1b7c3f9a5d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.add_column(sa.Column("chosen_candidate_id", sa.String(), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, candidates_json, chosen_index FROM pending_imports")
    )
    for row_id, candidates_json, chosen_index in rows.fetchall():
        candidates = json.loads(candidates_json or "[]")
        for candidate in candidates:
            candidate.setdefault("id", uuid.uuid4().hex)
        chosen = (
            candidates[chosen_index]["id"]
            if chosen_index is not None and 0 <= chosen_index < len(candidates)
            else None
        )
        connection.execute(
            sa.text(
                "UPDATE pending_imports SET candidates_json = :candidates, "
                "chosen_candidate_id = :chosen WHERE id = :id"
            ),
            {"candidates": json.dumps(candidates), "chosen": chosen, "id": row_id},
        )

    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.drop_column("chosen_index")


def downgrade() -> None:
    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.add_column(sa.Column("chosen_index", sa.Integer(), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, candidates_json, chosen_candidate_id FROM pending_imports")
    )
    for row_id, candidates_json, chosen_id in rows.fetchall():
        ids = [c.get("id") for c in json.loads(candidates_json or "[]")]
        chosen = ids.index(chosen_id) if chosen_id in ids else None
        connection.execute(
            sa.text("UPDATE pending_imports SET chosen_index = :chosen WHERE id = :id"),
            {"chosen": chosen, "id": row_id},
        )

    with op.batch_alter_table("pending_imports") as batch_op:
        batch_op.drop_column("chosen_candidate_id")
