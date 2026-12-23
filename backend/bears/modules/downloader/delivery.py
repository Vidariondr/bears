"""The downloader's files: each attempt downloads into a folder of its own inside the downloads
folder (`attempt_folder`); a file sent to the importer is moved into the import folder under its
own name (made unique when the name is taken, `import_destination`), then reported with
`record_arrival`.

Every removal here only touches the downloads folder's own `bears-…` subfolders."""

import shutil
from pathlib import Path

from bears.config import settings
from bears.core.files import atomic_move


def attempt_folder(row_id: int, attempt_id: int) -> Path:
    """The folder an attempt (a Soulseek transfer or a YouTube fetch) downloads into."""
    return settings.downloads_dir / f"bears-{row_id}-{attempt_id}"


def _ours(folder: Path) -> bool:
    return folder.parent == settings.downloads_dir and folder.name.startswith("bears-")


def remove_attempt_folder(folder: Path) -> None:
    """Remove an attempt's folder and whatever of its download arrived."""
    if _ours(folder) and folder.is_dir():
        shutil.rmtree(folder, ignore_errors=True)


def finished_file(folder: Path) -> Path | None:
    """The file a download finished into `folder` (the only one; the biggest if there are
    more)."""
    if not folder.is_dir():
        return None
    files = [p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")]
    return max(files, key=lambda p: p.stat().st_size, default=None)


def free_path(folder: Path, name: str) -> Path:
    """`folder / name`, or `name (2)`, `name (3)`... with its extension kept, when taken."""
    candidate = folder / name
    stem, dot, extension = name.rpartition(".")
    if not dot:
        stem, extension = name, ""
    number = 2
    while candidate.exists():
        candidate = folder / (f"{stem} ({number}).{extension}" if dot else f"{stem} ({number})")
        number += 1
    return candidate


def remove_download_folder(path: Path) -> None:
    """Remove the (now empty) folder a download finished in, when it's one of the downloads
    folder's own subfolders."""
    folder = path.parent
    if _ours(folder) and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def delete_download(path: Path) -> None:
    """Delete a downloaded file and its folder, when it's in one of the downloads folder's own
    subfolders."""
    if not _ours(path.parent):
        return
    path.unlink(missing_ok=True)
    remove_download_folder(path)


def import_destination(path: Path) -> Path:
    """Where a downloaded file goes in the import folder: its own name, made unique."""
    return free_path(settings.import_dir, path.name)


def move_to(path: Path, destination: Path) -> None:
    """Move a downloaded file to `destination` (in the import folder). Blocking: a move across
    volumes copies, so callers run it off the event loop."""
    atomic_move(path, destination)
    remove_download_folder(path)
