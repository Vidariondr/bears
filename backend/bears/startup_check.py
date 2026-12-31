"""Startup write check: before Bears serves (and before migrations touch `bears.db`), make sure
it can write every place it needs to, and if not, exit with one line that says how to fix it.

It first runs the settings check (`bears.config.enforce_environment`): a missing required or a
removed setting exits the same way.

The image never runs as root and never `chown`s anything, so changing Bears' `user:` on an existing
install leaves old files owned by the previous uid. This check turns that into a clear error
instead of a confusing crash later.

With `--require-mounts` (the container entrypoint passes it) it also refuses a music folder that
isn't mounted from the host: the image declares no `VOLUME`, so Docker doesn't quietly give an
unmounted one an anonymous volume, and this check names the mount to add.

Run as `python -m bears.startup_check --require-mounts` from the container entrypoint.
"""

import os
import re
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


def _music_folders(config: Settings) -> list[str]:
    """The `Settings` fields of the music folders the modules that are on need, in the order
    both checks report them. The import folder: the Importer, and the Downloader, which hands
    finished files to it even while the Importer is off. The library folder always: the Library
    scan runs whatever modules are on. The downloads folder: only the Downloader."""
    names = []
    if config.module_enabled("importer") or config.module_enabled("downloader"):
        names.append("import_dir")
    names.append("library_dir")
    if config.module_enabled("downloader"):
        names.append("downloads_dir")
    return names


def write_problem(config: Settings) -> str | None:
    """The one-line failure message for the first place Bears can't write, or None if it can
    write everywhere. `bears.db` and its SQLite side files are only checked if they exist."""
    if not _can_write_folder(config.state_dir):
        return _state_problem(config.state_dir, config.state_dir)
    for suffix in _DB_SIDECAR_SUFFIXES:
        db_file = config.db_path.with_name(config.db_path.name + suffix)
        if db_file.exists() and not _can_write_file(db_file):
            return _state_problem(db_file, config.state_dir)
    for name in _music_folders(config):
        folder: Path = getattr(config, name)
        if not _can_write_folder(folder):
            return _music_folder_problem(folder)
    return None


_MOUNTINFO = Path("/proc/self/mountinfo")


def mount_points(mountinfo: str) -> list[Path]:
    """The mount points in `mountinfo` (`/proc/self/mountinfo`'s text): each line's fifth field,
    with the kernel's octal escapes (`\\040` for a space) decoded."""
    points = []
    for line in mountinfo.splitlines():
        fields = line.split(" ")
        if len(fields) > 4:
            points.append(Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])))
    return points


# What the user mounts at each folder, for the fix.
_WHAT_TO_MOUNT = {
    "import_dir": "your import folder",
    "library_dir": "Navidrome's music folder",
    "downloads_dir": "slskd's downloads folder",
}


def mount_problem(config: Settings, mountinfo: str) -> str | None:
    """In the image: the one-line failure message for the first music folder that isn't
    mounted from the host, or None. A folder is mounted when a mount other than the container's
    own root holds it: a bind mount or a named volume on it, or on a folder above it. One left
    unmounted is the image's own folder, so what Bears writes there stays in the container (and
    an empty library folder looks like an empty Library)."""
    points = [p for p in mount_points(mountinfo) if p != Path("/")]
    for name in _music_folders(config):
        folder: Path = getattr(config, name)
        # A symlink into a mounted folder is mounted too.
        if not any(f.is_relative_to(p) for f in {folder, folder.resolve()} for p in points):
            return (
                f"Bears can't start: {folder} isn't mounted from the host, so what Bears writes "
                f"there would stay inside the container. Fix: mount {_WHAT_TO_MOUNT[name]} "
                f"there in docker-compose.yml (volumes: - /your/folder:{folder})"
            )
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
    # Only the image's entrypoint asks for the mount check: outside a container a folder on `/`
    # is normal.
    if message is None and "--require-mounts" in sys.argv[1:]:
        message = mount_problem(settings, _MOUNTINFO.read_text())
    if message is not None:
        print(message, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
