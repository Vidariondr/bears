"""Deleting Leftover folders (`bears.core.library.leftovers`): one Library edit that moves every
file and empty folder in the picked folders to the set-aside area, so Undo puts them back. No
track is touched, so there is no Navidrome PID at stake.

Dismissed folders (`DismissedFolder`) are kept off the list and out of Delete, by the rule in
`bears.core.library.leftovers`. Dismissing and bringing back change no files, so they aren't
Library edits."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.library.leftovers import (
    LeftoverFolder,
    dismissed_overlap,
    entries,
    holds_audio,
    leftover_folders,
)
from bears.core.library_edits import Edit, EditRefused, EditResult, FileMove, apply, set_aside
from bears.modules.library.models import DismissedFolder

GONE = "“{name}” is no longer in your music folder. Reload the list and try again."
GAINED_AUDIO = "“{name}” has audio in it now, so nothing was deleted."
NONE_PICKED = "Pick at least one folder to delete."
NONE_PICKED_DISMISS = "Pick at least one folder to dismiss."
HAS_AUDIO = "“{name}” has audio in it, so nothing was dismissed."
NOT_LISTED = (
    "“{name}” isn't on the list now, so nothing was dismissed. Reload the list and try again."
)
IS_DISMISSED = "“{name}” is a Dismissed folder, so nothing was deleted."
IN_DISMISSED = "“{name}” is in the Dismissed folder “{dismissed}”, so nothing was deleted."
HOLDS_DISMISSED = "“{name}” holds the Dismissed folder “{dismissed}”, so nothing was deleted."


def label(count: int) -> str:
    return f"Delete {count} Leftover folder{'' if count == 1 else 's'}"


class DismissRefused(Exception):
    """A Dismiss that was turned down, nothing dismissed; the message is for the user."""


def _found(root: Path, relative: str) -> Path | None:
    """The folder at `relative` in the music folder `root`; None when it's no longer a folder
    there (or is `root` itself, or outside it)."""
    folder = (root / relative).resolve()
    if folder == root or not folder.is_relative_to(root) or not folder.is_dir():
        return None
    return folder


def _folder(root: Path, relative: str) -> Path:
    folder = _found(root, relative)
    if folder is None:
        raise EditRefused(GONE.format(name=relative))
    return folder


def _refuse_dismissed(root: Path, folder: Path, dismissed: list[Path]) -> None:
    shut = dismissed_overlap(folder, dismissed)
    if shut is None:
        return
    name, named = str(folder.relative_to(root)), str(shut.relative_to(root))
    if shut == folder:
        raise EditRefused(IS_DISMISSED.format(name=name))
    message = IN_DISMISSED if folder.is_relative_to(shut) else HOLDS_DISMISSED
    raise EditRefused(message.format(name=name, dismissed=named))


def _edit(relatives: list[str], dismissed: list[Path]) -> Edit:
    root = settings.library_dir.resolve()
    folders = list(dict.fromkeys(_folder(root, r) for r in relatives))
    if not folders:
        raise EditRefused(NONE_PICKED)
    for folder in folders:
        _refuse_dismissed(root, folder, dismissed)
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


async def delete_leftover_folders(session: AsyncSession, relatives: list[str]) -> EditResult:
    """Delete these Leftover folders (paths relative to the music folder) and everything in them,
    as one edit. Raises EditRefused when one is gone, has gained audio since it was listed, or is,
    is in or holds a Dismissed folder (nothing is deleted then), or EditFailed (everything put
    back)."""
    root = settings.library_dir.resolve()
    dismissed = [root / row for row in await session.scalars(select(DismissedFolder.path))]
    return await apply(await asyncio.to_thread(_edit, relatives, dismissed))


# --- Dismissed folders -------------------------------------------------------------------------


async def dismissed_folders(session: AsyncSession) -> list[str]:
    """The Dismissed folders, relative to the music folder, sorted. One that is no longer a
    folder there (deleted or renamed outside Bears, or tidied away by a Library edit) is forgotten
    now: a folder made later at that path isn't dismissed."""
    root = settings.library_dir.resolve()
    rows = list(await session.scalars(select(DismissedFolder)))
    gone = [row.id for row in rows if not await asyncio.to_thread((root / row.path).is_dir)]
    if gone:
        await session.execute(delete(DismissedFolder).where(DismissedFolder.id.in_(gone)))
        await session.commit()
    return sorted(row.path for row in rows if row.id not in gone)


async def listed(session: AsyncSession) -> tuple[list[LeftoverFolder], list[str]]:
    """The Leftover folders, leaving out the Dismissed ones and everything under them, and the
    Dismissed folders (relative to the music folder)."""
    root = settings.library_dir.resolve()
    dismissed = await dismissed_folders(session)
    found = await asyncio.to_thread(leftover_folders, root, [root / d for d in dismissed])
    return found, dismissed


def _dismissable(root: Path, relatives: list[str], dismissed: set[str]) -> set[str]:
    """The picked folders' paths, each a Leftover folder as listed now (or already a Dismissed
    one, from a list gone stale in another tab); raises DismissRefused for any other."""
    if not relatives:
        raise DismissRefused(NONE_PICKED_DISMISS)
    listed = {
        str(f.path.relative_to(root)) for f in leftover_folders(root, [root / d for d in dismissed])
    }
    paths = set()
    for relative in relatives:
        folder = _found(root, relative)
        if folder is None:
            raise DismissRefused(GONE.format(name=relative))
        path = str(folder.relative_to(root))
        if path not in listed and path not in dismissed:
            message = HAS_AUDIO if holds_audio(folder) else NOT_LISTED
            raise DismissRefused(message.format(name=path))
        paths.add(path)
    return paths


async def dismiss(session: AsyncSession, relatives: list[str]) -> None:
    """Dismiss these Leftover folders (as listed: relative to the music folder). Raises
    DismissRefused when one is no longer a folder there, or isn't a Leftover folder as listed
    now (nothing is dismissed then)."""
    root = settings.library_dir.resolve()
    known = set(await session.scalars(select(DismissedFolder.path)))
    paths = await asyncio.to_thread(_dismissable, root, relatives, known)
    now = datetime.now(UTC).replace(tzinfo=None)
    session.add_all(DismissedFolder(path=p, created_at=now) for p in sorted(paths - known))
    await session.commit()


async def bring_back(session: AsyncSession, relative: str) -> None:
    """Bring back a Dismissed folder: it's listed again if it's still a Leftover folder."""
    await session.execute(delete(DismissedFolder).where(DismissedFolder.path == relative))
    await session.commit()
