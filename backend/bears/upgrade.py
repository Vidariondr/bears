"""Migrating the database at start, safely: Bears never runs on a database a newer Bears wrote,
and backs it up before any migration touches it.

- A revision this code doesn't know (the database is newer: a downgrade) refuses start. Downgrades
  aren't supported; the backup taken before the upgrade is the way back.
- With migrations pending, an online SQLite backup goes to `<state>/backups/bears-<old
  version>-<timestamp>.db` first (the newest `BACKUPS_KEPT` kept); a failed copy refuses to
  migrate.
- The database remembers which Bears last ran on it in SQLite's `user_version` (no table, so no
  migration), which names the backup; a database from before this has none ("unknown").

Run as `python -m bears.upgrade` from the container entrypoint, after `bears.startup_check`, and
from `scripts/dev`. What users see: `docs/install.md` "Upgrading"; the rules for migrations:
CONTRIBUTING.md.
"""

import logging
import re
import sqlite3
import sys
from contextlib import closing, suppress
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError

import bears
from bears.config import settings
from bears.core import logs
from bears.core.version import VERSION

log = logging.getLogger("bears.upgrade")  # not __name__: `python -m` makes that "__main__"

MIGRATIONS = Path(bears.__file__).resolve().parents[1] / "migrations"
BACKUPS_KEPT = 3
_STAMP = "%Y%m%dT%H%M%SZ"


class UpgradeRefused(Exception):
    """Bears can't start on this database; the message says why and what to do."""


def alembic_config(db_path: Path) -> Config:
    """The migrations against `db_path`. Built without alembic.ini: its logging setup
    (`fileConfig`) would turn off every logger Bears already has."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.attributes["db_path"] = db_path
    return config


def encode_version(version: str) -> int:
    """`X.Y.Z` as one integer for SQLite's `user_version`; 0 for anything else (or too big)."""
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", version)
    if match is None:
        return 0
    major, minor, patch = (int(part) for part in match.groups())
    if minor >= 1000 or patch >= 1000 or major >= 2000:
        return 0
    return major * 1_000_000 + minor * 1_000 + patch


def decode_version(number: int) -> str | None:
    if number <= 0:
        return None
    return f"{number // 1_000_000}.{number // 1_000 % 1_000}.{number % 1_000}"


def _read_state(db_path: Path) -> tuple[str | None, str | None]:
    """The database's Alembic revision and the Bears version that last ran on it."""
    if not db_path.exists():
        return None, None
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as db:
        (number,) = db.execute("PRAGMA user_version").fetchone()
        try:
            row = db.execute("SELECT version_num FROM alembic_version").fetchone()
        except sqlite3.OperationalError:  # no such table: never migrated
            row = None
    return (row[0] if row else None), decode_version(number)


def _write_version(db_path: Path) -> None:
    with closing(sqlite3.connect(db_path)) as db:
        db.execute(f"PRAGMA user_version = {encode_version(VERSION)}")
        db.commit()


def _backup_stamp(path: Path) -> str:
    # bears-<version>-<stamp>.db; a version may hold a "-" itself, the stamp never does.
    return path.stem.rsplit("-", 1)[-1]


def back_up(db_path: Path, old_version: str | None, now: datetime) -> Path:
    """Copy `db_path` with SQLite's online backup into its folder's `backups/`, keep the newest
    `BACKUPS_KEPT` there, and return the copy. Raises UpgradeRefused if the copy fails."""
    backups = db_path.parent / "backups"
    target = backups / f"bears-{old_version or 'unknown'}-{now.strftime(_STAMP)}.db"
    try:
        backups.mkdir(exist_ok=True)
        with (
            closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(target)) as destination,
        ):
            source.backup(destination)
    except (OSError, sqlite3.Error) as error:
        with suppress(OSError):  # a partial copy
            target.unlink(missing_ok=True)
        log.error("Backing up the database to %s failed: %r", target, error)
        raise UpgradeRefused(
            f"Bears can't start: backing up the database to {target} before migrating it "
            f"failed, so nothing was migrated. Fix: free space or make {backups} writable, "
            "then start Bears again"
        ) from None
    for old in sorted(backups.glob("bears-*.db"), key=_backup_stamp)[:-BACKUPS_KEPT]:
        old.unlink()
    return target


def upgrade_database(db_path: Path, *, now: datetime | None = None) -> None:
    """Migrate `db_path` to the newest revision, refusing a newer database and backing up an
    existing one first. Raises UpgradeRefused."""
    config = alembic_config(db_path)
    scripts = ScriptDirectory.from_config(config)
    head = scripts.get_current_head()
    revision, old_version = _read_state(db_path)
    if revision is not None:
        try:
            scripts.get_revision(revision)
        except CommandError:
            raise UpgradeRefused(
                f"This database was written by a newer Bears (rev {revision}). Run that version "
                "again, or restore the backup taken before the upgrade."
            ) from None
    if revision != head:
        if revision is not None:
            backup = back_up(db_path, old_version, now or datetime.now(UTC))
            log.info("Backed up the database to %s before migrating it", backup)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        command.upgrade(config, "head")
        before = (
            f"Bears {old_version or 'unknown'} (rev {revision})" if revision else "an empty one"
        )
        log.info("Migrated database from %s to Bears %s (rev %s)", before, VERSION, head)
    _write_version(db_path)


def main() -> None:
    logs.configure()
    try:
        upgrade_database(settings.db_path)
    except UpgradeRefused as refused:
        print(refused, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
