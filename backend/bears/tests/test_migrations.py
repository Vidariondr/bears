"""The Alembic migrations, which tests and the app otherwise never run (both build the schema
with `Base.metadata.create_all`): one head, and upgrading an empty database to it gives exactly
the schema the models describe."""

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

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
    import bears.modules.importer.models  # noqa: F401

    command.upgrade(alembic_config, "head")

    engine = create_engine(f"sqlite:///{settings.db_path}")
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []


def test_every_migration_downgrades_cleanly(alembic_config):
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
