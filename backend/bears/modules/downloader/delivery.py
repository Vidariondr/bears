"""Sending a downloaded file to the importer: moved into the import folder under its own name
(made unique when the name is taken), then reported with `record_arrival`."""

from pathlib import Path

from bears.config import settings
from bears.core.files import atomic_move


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
    if folder.parent == settings.downloads_dir and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def delete_download(path: Path) -> None:
    """Delete a downloaded file (an Unverified download) and its folder, when it's in one of the
    downloads folder's own subfolders."""
    if path.parent.parent != settings.downloads_dir:
        return
    path.unlink(missing_ok=True)
    remove_download_folder(path)


def move_to_import_folder(path: Path) -> Path:
    """Move the downloaded file into the import folder; returns where it is now."""
    destination = free_path(settings.import_dir, path.name)
    atomic_move(path, destination)
    remove_download_folder(path)
    return destination
