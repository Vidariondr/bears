"""Migrating at start (`bears.upgrade`): a newer database refuses start, an existing one is backed
up before any migration (newest 3 kept; a failed copy refuses), and every released version's
database snapshot migrates to head."""

import logging
import os
import re
import sqlite3
import subprocess
import tomllib
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

# Every module's tables on Base.metadata, as migrations/env.py registers them.
import bears.core.library.models
import bears.modules.discovery.models
import bears.modules.downloader.models
import bears.modules.importer.models
import bears.modules.library.models  # noqa: F401
from bears import upgrade
from bears.config import settings
from bears.core.models import Base
from bears.core.version import VERSION
from bears.upgrade import UpgradeRefused, alembic_config, upgrade_database

REPO_ROOT = Path(__file__).resolve().parents[3]
# One `vX.Y.Z.sql` per released version (`sqlite3 bears.db .dump`), added at each release.
SNAPSHOTS = Path(__file__).parent / "fixtures" / "db-snapshots"
NOW = datetime(2027, 1, 2, 3, 4, 5, tzinfo=UTC)

SCRIPTS = ScriptDirectory.from_config(alembic_config(Path("unused.db")))
HEAD = SCRIPTS.get_current_head()
FIRST = SCRIPTS.get_bases()[0]


@pytest.fixture(autouse=True)
def _logger_on(monkeypatch):
    # A migration test run in this process before (alembic.ini's fileConfig) disables every
    # logger that existed then; the real start never loads alembic.ini.
    monkeypatch.setattr(logging.getLogger("bears.upgrade"), "disabled", False)


@pytest.fixture
def db(tmp_path) -> Path:
    return tmp_path / "state" / "bears.db"


def _at(db: Path, revision: str, version: str | None = None) -> Path:
    db.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(db), revision)
    if version is not None:
        with closing(sqlite3.connect(db)) as connection:
            connection.execute(f"PRAGMA user_version = {upgrade.encode_version(version)}")
    return db


def _revision(db: Path) -> str:
    with closing(sqlite3.connect(db)) as connection:
        return connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]


def _user_version(db: Path) -> int:
    with closing(sqlite3.connect(db)) as connection:
        return connection.execute("PRAGMA user_version").fetchone()[0]


def _matches_the_models(db: Path) -> bool:
    engine = create_engine(f"sqlite:///{db}")
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    return diff == []


def _backups(db: Path) -> list[str]:
    return sorted(p.name for p in (db.parent / "backups").glob("*"))


def test_the_version_is_pyprojects():
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    assert pyproject["project"]["version"] == VERSION


def test_the_api_description_carries_the_version():
    from bears.main import app

    assert app.openapi()["info"]["version"] == VERSION


def test_a_new_database_is_created_at_head_with_no_backup(db, caplog):
    with caplog.at_level(logging.INFO, logger="bears"):
        upgrade_database(db, now=NOW)

    assert _revision(db) == HEAD
    assert _user_version(db) == upgrade.encode_version(VERSION)
    assert not (db.parent / "backups").exists()
    assert f"Migrated database from an empty one to Bears {VERSION} (rev {HEAD})" in caplog.text


def test_a_database_at_head_is_left_alone(db, caplog):
    _at(db, "head", "0.1.0")

    with caplog.at_level(logging.INFO, logger="bears"):
        upgrade_database(db, now=NOW)

    assert not (db.parent / "backups").exists()
    assert "Migrated" not in caplog.text
    assert _user_version(db) == upgrade.encode_version(VERSION)  # now this Bears ran on it


def test_pending_migrations_back_up_the_database_first(db, caplog):
    _at(db, FIRST, "0.1.0")

    with caplog.at_level(logging.INFO, logger="bears"):
        upgrade_database(db, now=NOW)

    backup = db.parent / "backups" / "bears-0.1.0-20270102T030405Z.db"
    assert _backups(db) == [backup.name]
    assert _revision(backup) == FIRST  # the database as it was before
    assert _revision(db) == HEAD
    assert f"Backed up the database to {backup}" in caplog.text
    assert (
        f"Migrated database from Bears 0.1.0 (rev {FIRST}) to Bears {VERSION} (rev {HEAD})"
        in caplog.text
    )


def test_a_database_from_before_versions_were_recorded_is_backed_up_as_unknown(db):
    _at(db, FIRST)

    upgrade_database(db, now=NOW)

    assert _backups(db) == ["bears-unknown-20270102T030405Z.db"]


def test_a_database_from_a_newer_bears_refuses_start_untouched(db):
    _at(db, "head", "0.1.0")
    with closing(sqlite3.connect(db)) as connection:
        connection.execute("UPDATE alembic_version SET version_num = 'ffff00001111'")
        connection.commit()

    with pytest.raises(UpgradeRefused) as refused:
        upgrade_database(db, now=NOW)

    assert str(refused.value) == (
        "This database was written by a newer Bears (rev ffff00001111). Run that version again, "
        "or restore the backup taken before the upgrade."
    )
    assert _revision(db) == "ffff00001111"
    assert _user_version(db) == upgrade.encode_version("0.1.0")
    assert not (db.parent / "backups").exists()


def test_only_the_newest_three_backups_are_kept(db):
    backups = db.parent / "backups"
    backups.mkdir(parents=True)
    # Named by an older and a newer version: the timestamp orders them, not the name.
    for days, version in [(4, "0.9.0"), (3, "0.1.0"), (2, "0.9.0"), (1, "0.1.0")]:
        stamp = (NOW - timedelta(days=days)).strftime("%Y%m%dT%H%M%SZ")
        (backups / f"bears-{version}-{stamp}.db").touch()
    (backups / "notes.txt").touch()  # not Bears' own: never removed
    _at(db, FIRST, "0.2.0")

    upgrade_database(db, now=NOW)

    assert _backups(db) == [
        "bears-0.1.0-20270101T030405Z.db",
        "bears-0.2.0-20270102T030405Z.db",
        "bears-0.9.0-20261231T030405Z.db",
        "notes.txt",
    ]


def test_a_failed_backup_refuses_to_migrate(db):
    _at(db, FIRST, "0.1.0")
    (db.parent / "backups").write_text("a file where the backups folder goes")

    with pytest.raises(UpgradeRefused) as refused:
        upgrade_database(db, now=NOW)

    message = str(refused.value)
    assert message.startswith("Bears can't start: backing up the database to ")
    assert "nothing was migrated" in message
    assert "\n" not in message
    assert _revision(db) == FIRST


def test_the_entry_point_prints_a_refusal_and_exits_1(db, monkeypatch, capsys):
    _at(db, FIRST, "0.1.0")
    (db.parent / "backups").write_text("")
    monkeypatch.setattr(settings, "db_path", db)

    with pytest.raises(SystemExit) as exited:
        upgrade.main()

    assert exited.value.code == 1
    assert "Bears can't start: backing up the database" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("version", "number"),
    [("0.1.0", 1_000), ("1.2.3", 1_002_003), ("0.3.0rc1", 3_000), ("dev", 0), ("0.1000.0", 0)],
)
def test_versions_fit_sqlite_user_version(version, number):
    assert upgrade.encode_version(version) == number
    if number:
        assert upgrade.decode_version(number) == re.match(r"\d+\.\d+\.\d+", version)[0]
    else:
        assert upgrade.decode_version(number) is None


# --- Released versions' databases ------------------------------------------------------------


def _migrates_to_head(snapshot: Path, tmp_path: Path) -> bool:
    db = tmp_path / snapshot.stem / "bears.db"
    db.parent.mkdir(parents=True)
    with closing(sqlite3.connect(db)) as connection:
        connection.executescript(snapshot.read_text())
    upgrade_database(db, now=NOW)
    return _revision(db) == HEAD and _matches_the_models(db)


@pytest.mark.parametrize("snapshot", sorted(SNAPSHOTS.glob("v*.sql")), ids=lambda p: p.stem)
def test_every_released_database_migrates_to_head(snapshot, tmp_path):
    assert _migrates_to_head(snapshot, tmp_path)


def test_the_snapshot_harness_migrates_a_synthetic_snapshot(tmp_path):
    old = _at(tmp_path / "old" / "bears.db", FIRST, "0.0.1")
    with closing(sqlite3.connect(old)) as connection:
        snapshot = tmp_path / "v0.0.1.sql"
        snapshot.write_text("\n".join(connection.iterdump()))

    assert _migrates_to_head(snapshot, tmp_path)


def _git_env() -> dict[str, str]:
    # A hook's GIT_DIR/GIT_INDEX_FILE would point git at the repo being committed to.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return {**env, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def latest_release_tag(repo: Path) -> str | None:
    """The newest `vX.Y.Z` tag in `repo`, or None with none (or no git checkout)."""
    try:
        listed = subprocess.run(
            ["git", "tag", "--list", "v*"],
            cwd=repo,
            env=_git_env(),
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return None
    releases = [t for t in listed if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    return max(releases, key=lambda t: tuple(int(n) for n in t[1:].split(".")), default=None)


def missing_snapshot(repo: Path, snapshots: Path) -> str | None:
    """The latest release tag when `snapshots` has no database snapshot for it, else None."""
    tag = latest_release_tag(repo)
    if tag is None or (snapshots / f"{tag}.sql").exists():
        return None
    return tag


def test_the_latest_release_has_a_database_snapshot():
    tag = missing_snapshot(REPO_ROOT, SNAPSHOTS)
    assert tag is None, (
        f"No database snapshot for {tag}: add {SNAPSHOTS / tag}.sql "
        "(`sqlite3 bears.db .dump` of a database that release wrote)"
    )


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, env=_git_env(), check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(
        repo,
        *("-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"),
        *("commit", "-q", "--allow-empty", "-m", "x"),
    )
    return repo


def test_latest_release_tag_reads_the_newest_version_tag(repo):
    assert latest_release_tag(repo) is None
    for tag in ["v0.2.0", "v0.10.0", "v0.9.1", "v1.0.0-rc1", "other"]:
        _git(repo, "tag", tag)

    assert latest_release_tag(repo) == "v0.10.0"


def test_only_a_latest_release_without_a_snapshot_is_missing(repo, tmp_path):
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    assert missing_snapshot(repo, snapshots) is None  # no release yet

    _git(repo, "tag", "v0.1.0")
    assert missing_snapshot(repo, snapshots) == "v0.1.0"

    (snapshots / "v0.1.0.sql").touch()
    assert missing_snapshot(repo, snapshots) is None
