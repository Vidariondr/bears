"""Startup write check: before Bears serves (and before migrations touch `bears.db`), make sure
it can write every place it needs to, and if not, exit with one line that says how to fix it.

It first runs the settings check (`bears.config.enforce_environment`): a missing required or a
removed setting exits the same way.

The image never runs as root and never `chown`s anything, so changing Bears' `user:` on an existing
install leaves old files owned by the previous uid. This check turns that into a clear error
instead of a confusing crash later.

Run as `python -m bears.startup_check` from the container entrypoint.
"""

import os
import sys
import tempfile
from pathlib import Path

from bears.config import Settings, SettingsRefused, enforce_environment, settings

# SQLite's side files next to bears.db; one left behind by a previous uid blocks the database
# just as much as bears.db itself.
_DB_SIDECAR_SUFFIXES = ("", "-wal", "-shm", "-journal")


def _can_write_folder(folder: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def _can_write_file(path: Path) -> bool:
    try:
        with path.open("r+b"):
            return True
    except OSError:
        return False


def _ownership(path: Path) -> str:
    st = path.stat()
    return (
        f"owned by uid {st.st_uid}, gid {st.st_gid}; "
        f"Bears runs as uid {os.getuid()}, gid {os.getgid()}"
    )


def _missing(path: Path) -> str:
    return (
        f"Bears can't start: {path} doesn't exist. "
        "Fix: create it, or mount it in docker-compose.yml"
    )


def _state_problem(path: Path, state_dir: Path) -> str:
    """Bears' own state: safe to hand over to the new uid wholesale."""
    if not path.exists():
        return _missing(path)
    return (
        f"Bears can't write to {path} ({_ownership(path)}). "
        "Fix: docker compose run --rm --no-deps --user 0 bears chown "
        f"-R {os.getuid()}:{os.getgid()} {state_dir}"
    )


def _music_folder_problem(folder: Path) -> str:
    """The user's real music folders, and the downloads folder slskd shares: never suggest
    chowning them, suggest running as their owner instead."""
    if not folder.exists():
        return _missing(folder)
    st = folder.stat()
    if st.st_uid == 0:
        fix = (
            "it's owned by root, which Bears never runs as; on the host, give the folder to "
            "the user whose uid:gid is Bears' `user:` in docker-compose.yml"
        )
    else:
        fix = (
            f'set `user: "{st.st_uid}:{st.st_gid}"` on Bears in docker-compose.yml to match '
            "the folder's owner"
        )
    return f"Bears can't write to {folder} ({_ownership(folder)}). Fix: {fix}"


def write_problem(config: Settings) -> str | None:
    """The one-line failure message for the first place Bears can't write, or None if it can
    write everywhere. `bears.db` and its SQLite side files are only checked if they exist."""
    if not _can_write_folder(config.state_dir):
        return _state_problem(config.state_dir, config.state_dir)
    for suffix in _DB_SIDECAR_SUFFIXES:
        db_file = config.db_path.with_name(config.db_path.name + suffix)
        if db_file.exists() and not _can_write_file(db_file):
            return _state_problem(db_file, config.state_dir)
    folders = [config.import_dir, config.library_dir]
    if config.module_enabled("downloader"):  # only the downloader uses the downloads folder
        folders.append(config.downloads_dir)
    for folder in folders:
        if not _can_write_folder(folder):
            return _music_folder_problem(folder)
    return None


def main() -> None:
    # Settings first: a missing or removed one refuses before migrations run. The app logs the
    # warnings itself when it starts.
    try:
        enforce_environment(settings, log_problems=False)
    except SettingsRefused as refused:
        print(refused, file=sys.stderr)
        sys.exit(1)
    message = write_problem(settings)
    if message is not None:
        print(message, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
