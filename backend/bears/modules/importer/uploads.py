"""Files uploaded from the browser into the import folder, one file per request.

Each file streams into `.uploading/` (a dot-directory, which the watcher skips) and is moved
into place only once complete, so the watcher never matches half a file. The files of one
upload that sit in a folder all go into the same folder, renamed `Folder (2)` when its name is
already taken, so the same album uploaded twice makes two Incoming albums, not one merged one.
"""

import asyncio
import errno
import os
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path, PurePosixPath

from bears.core.files import atomic_move
from bears.core.tags import AUDIO_EXTENSIONS

UPLOADING_DIR = ".uploading"
# A folder's cover image comes along with its audio: `cover.jpg`, `Folder.png`, `front.jpeg`.
COVER_STEMS = {"cover", "folder", "front"}
COVER_EXTENSIONS = {".jpg", ".jpeg", ".png"}

STALE_AFTER_S = 24 * 60 * 60

OUT_OF_SPACE = "The server ran out of space"


class UploadRefused(Exception):
    """A path or kind of file Bears won't take; the message is for the user."""


class OutOfSpace(Exception):
    def __init__(self) -> None:
        super().__init__(OUT_OF_SPACE)


def free_path(folder: Path, name: str) -> Path:
    """`folder / name`, or `name (2)`, `name (3)`... with its extension kept, when taken."""
    candidate = folder / name
    stem, dot, extension = name.rpartition(".")
    if not dot or not stem:
        stem, dot, extension = name, "", ""
    number = 2
    while candidate.exists():
        candidate = folder / (f"{stem} ({number}).{extension}" if dot else f"{stem} ({number})")
        number += 1
    return candidate


def relative_upload_path(path: str) -> PurePosixPath:
    """The browser's path inside the upload, checked: relative, no `..`, no hidden parts (which
    the watcher would skip), and an audio file, or a cover image inside a folder."""
    parts = path.split("/")
    if not path or path.startswith("/") or "\\" in path or "\0" in path:
        raise UploadRefused(f"“{path}” isn't a path inside the upload.")
    if any(part in ("", ".", "..") or part.startswith(".") for part in parts):
        raise UploadRefused(f"“{path}” isn't a path inside the upload.")
    relative = PurePosixPath(*parts)
    suffix = relative.suffix.lower()
    cover = len(parts) > 1 and relative.stem.lower() in COVER_STEMS and suffix in COVER_EXTENSIONS
    if suffix not in AUDIO_EXTENSIONS and not cover:
        raise UploadRefused(
            f"“{relative.name}” isn't an audio file, so it can't be uploaded to the import folder."
        )
    return relative


class Uploads:
    """Keeps, per upload, which folder each of its top-level folders went into."""

    def __init__(self) -> None:
        self._folders: dict[tuple[str, str], str] = {}
        self._lock = asyncio.Lock()

    async def receive(
        self, import_dir: Path, upload_id: str, path: str, chunks: AsyncIterator[bytes]
    ) -> PurePosixPath:
        """Stream one file of an upload into the import folder; returns where it landed,
        relative to the import folder. Nothing is left behind when it fails or is cancelled."""
        relative = relative_upload_path(path)
        temp_dir = import_dir / UPLOADING_DIR
        temp_dir.mkdir(parents=True, exist_ok=True)
        _purge_stale(temp_dir)
        temp = temp_dir / f"{uuid.uuid4().hex}.part"
        try:
            with open(temp, "wb") as out:
                async for chunk in chunks:
                    out.write(chunk)
            async with self._lock:
                folder = self._folder(import_dir, upload_id, relative)
                destination = free_path(folder, relative.name)
                atomic_move(temp, destination)
        except OSError as exc:
            temp.unlink(missing_ok=True)
            if exc.errno == errno.ENOSPC:
                raise OutOfSpace() from exc
            raise
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
        return PurePosixPath(destination.relative_to(import_dir).as_posix())

    def _folder(self, import_dir: Path, upload_id: str, relative: PurePosixPath) -> Path:
        """The folder this file goes in: the import folder itself for a loose file, else its
        upload's (possibly renamed) top-level folder plus its own subfolders."""
        if len(relative.parts) == 1:
            return import_dir
        top = relative.parts[0]
        key = (upload_id, top)
        name = self._folders.get(key)
        if name is None:
            name = free_path(import_dir, top).name
            self._folders[key] = name
        folder = import_dir.joinpath(name, *relative.parts[1:-1])
        os.makedirs(folder, exist_ok=True)
        return folder


def _purge_stale(temp_dir: Path) -> None:
    """Partial files a crash left behind (a cancelled upload removes its own)."""
    cutoff = time.time() - STALE_AFTER_S
    for part in temp_dir.glob("*.part"):
        try:
            if part.stat().st_mtime < cutoff:
                part.unlink()
        except OSError:
            continue


uploads = Uploads()
