"""Atomic filesystem helpers. Used by the importer, tag editor, and audio editor so a crash
or concurrent Navidrome scan never observes a half-written file."""

import os
import tempfile
from pathlib import Path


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
    os.replace(src, dst)


def write_cover_jpg(album_dir: Path, image_bytes: bytes) -> Path:
    cover_path = album_dir / "cover.jpg"
    atomic_write_bytes(cover_path, image_bytes)
    return cover_path
