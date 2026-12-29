"""The set-aside area: what a Library edit or an Accept takes out of the music folder (audio
another file replaced, an old Embedded or Folder cover) waits here, in Bears' state folder,
for Undo (a Library edit's) or to be got back by hand. Bears never deletes a library file
outright. One folder per edit or Accepted file; purged after `KEEP_DAYS`."""

import logging
import os
import shutil
import tempfile
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from bears.config import settings
from bears.core.covers import CoverImage, folder_cover_files, write_folder_cover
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


def _free_name(folder: Path, path: Path) -> Path:
    """`path`'s name in `folder`, numbered when taken."""
    target = folder / path.name
    n = 1
    while target.exists():
        target = folder / f"{path.stem}.{n}{path.suffix}"
        n += 1
    return target


def move_aside(folder: Path, path: Path) -> Path:
    """Move `path` into `folder`, keeping its name unless taken; returns where it went."""
    target = _free_name(folder, path)
    atomic_move(path, target)
    return target


def copy_aside(folder: Path, path: Path) -> Path:
    """Copy `path` into `folder` (named as `move_aside` names), leaving `path` in place: for a
    library file about to be replaced in one atomic step, so its path is never empty, not even
    for the moment a Navidrome scan could catch. Returns the copy; a half-written one never
    remains."""
    target = _free_name(folder, path)
    fd, tmp_name = tempfile.mkstemp(dir=folder, prefix=f".{target.name}.")
    try:
        with os.fdopen(fd, "wb") as tmp_file, open(path, "rb") as src_file:
            shutil.copyfileobj(src_file, tmp_file)
        shutil.copystat(path, tmp_name)
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target


# What a Folder cover replacement set aside: (where it went, its name in the album folder).
SetAsideCovers = list[tuple[Path, str]]


def replace_folder_cover(
    album_dir: Path, image: CoverImage, folder: Callable[[], Path]
) -> tuple[Path, SetAsideCovers]:
    """Make `image` the album's only Folder cover, `cover.<ext>`, setting every old Folder cover
    file (`folder.webp`, `Front.png`, an old `cover.jpg`, ...) aside in `folder()` instead of
    deleting it, so Navidrome can't keep showing one of those. The album never lacks a Folder
    cover meanwhile: an old file of the new one's name is copied aside, then replaced
    atomically; the others go aside once the new one is in place. All or nothing: a failure
    puts the album folder back before it raises. Returns the new file and what went aside (for
    `put_back_folder_covers`). The one way the Library's Change cover and Accept do this."""
    name = f"cover.{image.ext}"
    old = folder_cover_files(album_dir)
    aside: SetAsideCovers = []
    written: Path | None = None
    try:
        for path in old:
            if path.name == name:
                aside.append((copy_aside(folder(), path), name))
        written = write_folder_cover(album_dir, image)
        for path in old:
            if path.name != name:
                aside.append((move_aside(folder(), path), path.name))
    except BaseException:
        put_back_folder_covers(album_dir, written, aside)
        raise
    return written, aside


def put_back_folder_covers(album_dir: Path, written: Path | None, aside: SetAsideCovers) -> None:
    """Undo `replace_folder_cover`: the new file goes, every set-aside one comes back."""
    if written is not None and written.name not in {name for _, name in aside}:
        written.unlink(missing_ok=True)
    for path, name in reversed(aside):
        atomic_move(path, album_dir / name)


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
