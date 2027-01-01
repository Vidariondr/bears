"""Leftover folders: folders in the music folder with no audio under them, only files left
behind (a `cover.jpg` from an album whose tracks have since moved, an empty `Disc 2/`). The
Library lists them so the user can delete them; Navidrome ignores them. A Dismissed folder (the
user took it off the list) is passed in as `dismissed`: it, everything under it and every folder
holding it are never listed, and `dismissed_overlap` says why one may not be deleted."""

import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from bears.core.tags import AUDIO_EXTENSIONS

# What counts as audio here is what Navidrome plays, not just what Bears reads: a folder whose
# `.wma` Navidrome lists is no Leftover. Navidrome takes any extension whose MIME type is
# `audio/*`: the list in its own `mime_types.yaml` (copied from the 0.65.0 binary, unchanged in
# 0.66.0, playlists `.m3u`/`.pls` included) plus Go's and the host's MIME tables, so a few
# more common audio extensions are added to stay on the safe side.
NAVIDROME_AUDIO_EXTENSIONS = AUDIO_EXTENSIONS | {
    ".aac", ".alac", ".m4b", ".wma", ".ape", ".mpc", ".shn", ".m3u", ".pls", ".dsf", ".wv",
    ".wvp", ".tak", ".mka", ".webm",
    # Not in Navidrome's own list: other audio types a MIME table may give `audio/*`.
    ".dff", ".mp2", ".mpga", ".m4p", ".au", ".snd", ".ra", ".mid", ".midi", ".caf", ".amr",
    ".spx", ".weba", ".m3u8",
}  # fmt: skip


@dataclass(frozen=True)
class LeftoverFile:
    name: str  # relative to its Leftover folder, e.g. "Disc 2/cover.jpg"
    size: int


@dataclass(frozen=True)
class LeftoverFolder:
    path: Path
    files: list[LeftoverFile]
    empty_folders: list[str]  # relative to the Leftover folder: folders with nothing in them


def _is_audio(name: str) -> bool:
    return Path(name).suffix.lower() in NAVIDROME_AUDIO_EXTENSIONS


def holds_audio(folder: Path) -> bool:
    """Whether anything under `folder` is an audio file Navidrome plays, hidden ones too. A
    symbolic link counts as audio: Bears can't tell what it leads to, so the folder is never a
    Leftover."""
    for dirpath, dirnames, filenames in os.walk(folder):
        if any(_is_audio(n) for n in filenames):
            return True
        if any(os.path.islink(os.path.join(dirpath, n)) for n in dirnames + filenames):
            return True
    return False


def contents(folder: Path) -> LeftoverFolder:
    """What's in one folder: its files (with sizes) and its empty sub-folders, the folder itself
    when it is empty."""
    files: list[LeftoverFile] = []
    empty: list[str] = []
    for dirpath, dirnames, filenames in os.walk(folder):
        here = Path(dirpath)
        for name in filenames:
            path = here / name
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            files.append(LeftoverFile(str(path.relative_to(folder)), size))
        if not dirnames and not filenames and here != folder:
            empty.append(str(here.relative_to(folder)))
    return LeftoverFolder(folder, sorted(files, key=lambda f: f.name), sorted(empty))


def entries(folder: Path) -> list[Path]:
    """Every file under `folder` and every folder with nothing in it (the folder itself when it
    is empty): what moving the folder away moves, one entry at a time."""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(folder):
        here = Path(dirpath)
        found += [here / name for name in filenames]
        if not dirnames and not filenames:
            found.append(here)
    return sorted(found)


def dismissed_overlap(folder: Path, dismissed: Iterable[Path]) -> Path | None:
    """The Dismissed folder that `folder` is, is under, or holds (all resolved paths), or None:
    such a folder is never listed by `leftover_folders`, so never deleted."""
    return next(
        (d for d in dismissed if folder.is_relative_to(d) or d.is_relative_to(folder)), None
    )


def leftover_folders(root: Path, dismissed: Iterable[Path] = ()) -> list[LeftoverFolder]:
    """Every Leftover folder under the music folder `root`, by path, never `root` itself or a
    hidden folder. Listed at the level the user knows it: a folder with no audio is listed when
    it holds files itself or nothing at all (an album folder with its old `cover.jpg`); one that
    only holds sub-folders with files (an artist folder whose albums are all Leftover folders)
    lists those instead. A listed folder's sub-folders aren't listed again. No listed folder
    overlaps a `dismissed` one (resolved paths; see `dismissed_overlap`): a Dismissed folder
    counts as audio for the folders holding it, and nothing under it is looked at."""
    root = root.resolve()
    shut = set(dismissed)
    audio: dict[Path, bool] = {}
    files: dict[Path, bool] = {}  # any file under it
    direct: dict[Path, bool] = {}  # a file in it
    children: dict[Path, list[Path]] = {}
    for dirpath, dirnames, filenames in os.walk(root, topdown=False):
        here = Path(dirpath)
        subs = [here / d for d in dirnames]
        children[here] = subs
        audio[here] = (
            any(_is_audio(n) for n in filenames)
            or any(os.path.islink(here / n) for n in dirnames + filenames)
            or any(audio.get(d, True) for d in subs)
            or here in shut
        )
        direct[here] = bool(filenames)
        files[here] = bool(filenames) or any(files.get(d, True) for d in subs)

    found: list[LeftoverFolder] = []

    def visit(folder: Path) -> None:
        if folder != root and (folder.name.startswith(".") or folder in shut):
            return
        if folder != root and not audio[folder] and (direct[folder] or not files[folder]):
            found.append(contents(folder))
            return
        for sub in children.get(folder, []):
            if sub in audio:
                visit(sub)

    visit(root)
    return sorted(found, key=lambda f: str(f.path))
