"""Atomic filesystem helpers. Used by the importer, tag editor, and audio editor so a crash
or concurrent Navidrome scan never observes a half-written file."""

import errno
import logging
import os
import shutil
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            tmp_file.write(data)
        os.replace(tmp_name, path)
    except Exception:
        os.unlink(tmp_name)
        raise


def atomic_move(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(src, dst)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        _cross_device_move(src, dst)


def _cross_device_move(src: Path, dst: Path) -> None:
    """Fallback for os.replace's EXDEV: src and dst are on different filesystems (e.g. separate
    Docker volumes for the import and library dirs), so a rename can't just repoint an inode.
    Copy the bytes onto dst's filesystem via a temp file, then os.replace within that filesystem
    so dst is never observed half-written, and only remove src once the copy is confirmed."""
    fd, tmp_name = tempfile.mkstemp(dir=dst.parent, prefix=f".{dst.name}.")
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            with open(src, "rb") as src_file:
                shutil.copyfileobj(src_file, tmp_file)
        shutil.copymode(src, tmp_name)
        os.replace(tmp_name, dst)
    except Exception:
        os.unlink(tmp_name)
        raise
    try:
        os.unlink(src)
    except OSError:
        logger.warning(
            "Copied %s to %s across devices but failed to remove the source file; "
            "it will be left behind as a duplicate.",
            src,
            dst,
            exc_info=True,
        )


def write_cover_jpg(album_dir: Path, image_bytes: bytes) -> Path:
    cover_path = album_dir / "cover.jpg"
    atomic_write_bytes(cover_path, image_bytes)
    return cover_path
