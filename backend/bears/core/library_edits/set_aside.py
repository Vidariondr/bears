"""The set-aside area: what a Library edit takes out of the music folder (audio another file
replaced, an old Embedded or Folder cover) waits here, in Bears' state folder, for Undo. One
folder per edit; purged after `KEEP_DAYS`."""

import logging
import shutil
import time
import uuid
from pathlib import Path

from bears.config import settings
from bears.core.files import atomic_move, atomic_write_bytes

logger = logging.getLogger(__name__)

KEEP_DAYS = 7


def area() -> Path:
    return settings.state_dir / "set-aside"


def planned_folder() -> Path:
    """A fresh folder for one edit's set-aside files, not made yet: an edit that plans what it
    sets aside (a Leftover folder's files, a left-behind Folder cover) names it before it runs,
    and moving the first file in makes it."""
    return area() / f"{int(time.time())}-{uuid.uuid4().hex[:8]}"


def new_folder() -> Path:
    """A fresh folder for one edit's set-aside files."""
    folder = planned_folder()
    folder.mkdir(parents=True)
    return folder


def move_aside(folder: Path, path: Path) -> Path:
    """Move `path` into `folder`, keeping its name unless taken; returns where it went."""
    target = folder / path.name
    n = 1
    while target.exists():
        target = folder / f"{path.stem}.{n}{path.suffix}"
        n += 1
    atomic_move(path, target)
    return target


def keep_bytes(folder: Path, name: str, data: bytes) -> Path:
    target = folder / name
    atomic_write_bytes(target, data)
    return target


def purge(now: float | None = None) -> int:
    """Remove every edit's set-aside folder older than `KEEP_DAYS`; returns how many went."""
    root = area()
    if not root.is_dir():
        return 0
    cutoff = (now if now is not None else time.time()) - KEEP_DAYS * 86400
    removed = 0
    for folder in root.iterdir():
        try:
            created = int(folder.name.split("-", 1)[0])
        except ValueError:
            continue
        if created < cutoff:
            shutil.rmtree(folder, ignore_errors=True)
            removed += 1
    if removed:
        logger.info("purged %d set-aside folder(s) older than %d days", removed, KEEP_DAYS)
    return removed
