"""Deleting Leftover folders (`bears.core.library.leftovers`): one Library edit that moves every
file and empty folder in the picked folders to the set-aside area, so Undo puts them back. No
track is touched, so there is no Navidrome PID at stake."""

import asyncio
from pathlib import Path

from bears.config import settings
from bears.core.library.leftovers import entries, holds_audio
from bears.core.library_edits import Edit, EditRefused, EditResult, FileMove, apply, set_aside

GONE = "“{name}” is no longer in your music folder. Reload the list and try again."
GAINED_AUDIO = "“{name}” has audio in it now, so nothing was deleted."
NONE_PICKED = "Pick at least one folder to delete."


def label(count: int) -> str:
    return f"Delete {count} Leftover folder{'' if count == 1 else 's'}"


def _folder(root: Path, relative: str) -> Path:
    folder = (root / relative).resolve()
    if folder == root or not folder.is_relative_to(root) or not folder.is_dir():
        raise EditRefused(GONE.format(name=relative))
    return folder


def _edit(relatives: list[str]) -> Edit:
    root = settings.library_dir.resolve()
    folders = list(dict.fromkeys(_folder(root, r) for r in relatives))
    if not folders:
        raise EditRefused(NONE_PICKED)
    # A folder inside another picked one goes with it.
    folders = [f for f in folders if not any(f != o and f.is_relative_to(o) for o in folders)]
    for folder in folders:
        if holds_audio(folder):
            raise EditRefused(GAINED_AUDIO.format(name=str(folder.relative_to(root))))
    aside = set_aside.planned_folder()
    moves = tuple(
        FileMove(path, aside / path.relative_to(root))
        for folder in folders
        for path in entries(folder)
    )
    return Edit(label(len(folders)), moves=moves, prune_folders=True)


async def delete_leftover_folders(relatives: list[str]) -> EditResult:
    """Delete these Leftover folders (paths relative to the music folder) and everything in them,
    as one edit. Raises EditRefused when one is gone or has gained audio since it was listed
    (nothing is deleted then), or EditFailed (everything put back)."""
    return await apply(await asyncio.to_thread(_edit, relatives))
