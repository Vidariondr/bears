"""The Alembic migrations, which tests and the app otherwise never run (both build the schema
with `Base.metadata.create_all`): one head, and upgrading an empty database to it gives exactly
the schema the models describe."""

import json
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from bears.config import settings
from bears.core.models import Base

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def alembic_config(tmp_path, monkeypatch) -> Config:
    # migrations/env.py takes the database from settings.db_path.
    monkeypatch.setattr(settings, "db_path", tmp_path / "bears.db")
    return Config(str(REPO_ROOT / "alembic.ini"))


def test_migrations_have_one_head(alembic_config):
    assert len(ScriptDirectory.from_config(alembic_config).get_heads()) == 1


def test_upgrading_an_empty_database_matches_the_models(alembic_config):
    # env.py registers every module's tables on Base.metadata; import it the same way.
    import bears.core.library.models
    import bears.modules.discovery.models
    import bears.modules.downloader.models
    import bears.modules.importer.models
    import bears.modules.library.models  # noqa: F401

    command.upgrade(alembic_config, "head")

    engine = create_engine(f"sqlite:///{settings.db_path}")
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []


def test_a_stored_choice_by_position_becomes_the_id_of_that_candidate(alembic_config):
    # The revision before Candidates had ids: the choice was a position in the list.
    command.upgrade(alembic_config, "e1b7c3f9a5d2")
    engine = create_engine(f"sqlite:///{settings.db_path}")
    candidates = [{"source": "itunes", "title": "First"}, {"source": "deezer", "title": "Second"}]
    with engine.begin() as connection:
        for row_id, chosen_index in (("second", 1), ("out-of-range", 5), ("none", None)):
            connection.execute(
                text(
                    "INSERT INTO pending_imports (id, source_path, status, candidates_json, "
                    "chosen_index, created_at, updated_at) VALUES (:id, '/x', 'accepted', "
                    ":candidates, :chosen, '2026-01-01', '2026-01-01')"
                ),
                {"id": row_id, "candidates": json.dumps(candidates), "chosen": chosen_index},
            )

    command.upgrade(alembic_config, "head")

    with engine.connect() as connection:
        rows = {
            row.id: row
            for row in connection.execute(
                text("SELECT id, candidates_json, chosen_candidate_id FROM pending_imports")
            )
        }
    engine.dispose()
    stored = json.loads(rows["second"].candidates_json)
    assert [c["title"] for c in stored] == ["First", "Second"]
    assert all(c["id"] for c in stored) and stored[0]["id"] != stored[1]["id"]
    assert rows["second"].chosen_candidate_id == stored[1]["id"]
    assert rows["out-of-range"].chosen_candidate_id is None
    assert rows["none"].chosen_candidate_id is None


def test_every_migration_downgrades_cleanly(alembic_config):
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
