"""Which Incoming tracks make one Incoming album by the folder they arrived in: a pure function
of the files' paths and disc tags (`.scratch/album-review/spec.md`, "Where an Incoming album
comes from"). The watcher stores what it returns (`IncomingAlbum`,
`PendingImport.incoming_album_id`)."""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from bears.core.library.grouping import AlbumTrack, scattered_folders

# A disc subfolder by name: "CD1", "CD 2", "Disc 1", "disk2", any case.
_DISC_FOLDER = re.compile(r"(cd|dis[ck])\s*\d+", re.IGNORECASE)

# The fewest files that make an Incoming album; a lone file stays a single Incoming track.
MIN_MEMBERS = 2


@dataclass(frozen=True)
class IncomingFile:
    """What grouping needs to know of one Incoming track: where it is and its disc tag."""

    path: Path
    disc: int | None


def is_disc_folder(folder: Path) -> bool:
    return _DISC_FOLDER.fullmatch(folder.name.strip()) is not None


def group_by_folder(import_dir: Path, files: Iterable[IncomingFile]) -> dict[Path, list[Path]]:
    """The Incoming albums among `files`, by album folder: the subfolder of `import_dir` the
    files sit directly in, or the parent of its disc subfolders (by folder name, or sibling
    folders that each hold one different disc tag: the Library's Scattered rule). Only folders
    holding at least `MIN_MEMBERS` files; files directly in `import_dir` are never grouped, and
    neither is `import_dir` ever an album folder. Members are sorted by path."""
    by_folder: dict[Path, list[IncomingFile]] = defaultdict(list)
    for file in files:
        folder = file.path.parent
        if folder != import_dir and folder.is_relative_to(import_dir):
            by_folder[folder].append(file)

    album_folder = {
        folder: folder.parent if is_disc_folder(folder) and folder.parent != import_dir else folder
        for folder in by_folder
    }

    siblings: dict[Path, list[Path]] = defaultdict(list)
    for folder in by_folder:
        if album_folder[folder] == folder and folder.parent != import_dir:
            siblings[folder.parent].append(folder)
    for parent, folders in siblings.items():
        if len(folders) < 2:
            continue
        tracks = [
            AlbumTrack(path=str(f.path), disc=f.disc, album=None, album_artist=None, year=None)
            for folder in folders
            for f in by_folder[folder]
        ]
        if scattered_folders(tracks) is None:
            for folder in folders:
                album_folder[folder] = parent

    groups: dict[Path, list[Path]] = defaultdict(list)
    for folder, members in by_folder.items():
        groups[album_folder[folder]].extend(f.path for f in members)
    return {
        folder: sorted(paths)
        for folder, paths in sorted(groups.items())
        if len(paths) >= MIN_MEMBERS
    }
