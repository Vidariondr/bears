"""Gather a Scattered album into one folder (Library ticket 08): every track moves to its full
layout path, as the importer's Accept would place it, without a retag (so no Navidrome id
changes). Sidecars named like a track (`Title.lrc`) move with it, a Folder cover moves in when
the target folder has none, and folders left completely empty are deleted. A folder that would
be left with only Folder covers (and empty sub-folders) has those set aside with the edit, so it
is deleted too rather than left as a Leftover folder. Everything else stays where it is and is
listed. One edit through the Library edit engine: all or nothing, one
Undo entry, one Navidrome scan."""

import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.covers import folder_cover_files
from bears.core.library import LibraryAlbum, LibraryTrack
from bears.core.library_edits import (
    Edit,
    EditPreview,
    EditRefused,
    EditResult,
    FileChange,
    FileMove,
    apply,
    moves,
    preview,
    set_aside,
)
from bears.modules.library.track_edits import ALBUM_GONE

LABEL = "Gather into one folder"
NOT_SCATTERED = "This album is already in one folder."
EDIT_ALBUM_FIRST = (
    "Its tracks don't all have the same album and album artist tags. Edit the album first."
)


class NotScatteredError(Exception):
    """Gather of an album that already sits in one folder. The message is for the user."""


@dataclass(frozen=True)
class TrackMove:
    track_id: int
    title: str | None
    src: Path
    dst: Path
    clash: bool


@dataclass(frozen=True)
class OtherMove:
    src: Path
    dst: Path
    clash: bool


@dataclass(frozen=True)
class LeftBehind:
    folder: Path
    files: list[str]  # names; a sub-folder ends in "/"


@dataclass(frozen=True)
class GatherPlan:
    into: Path | None  # the folder (or the parent of the disc folders) the album ends up in
    folder_count: int  # folders the moving tracks come from
    tracks: list[TrackMove]  # the tracks that move
    others: list[OtherMove]  # sidecars and a Folder cover
    left_behind: list[LeftBehind]
    blocked: list[str]
    edit: Edit


def _contents(folder: Path, leaving: set[Path]) -> list[str]:
    if not folder.is_dir():
        return []
    return sorted(
        p.name + ("/" if p.is_dir() else "") for p in folder.iterdir() if p not in leaving
    )


def _set_aside(sources: list[Path], leaving: set[Path]) -> list[FileMove]:
    """For each folder the Gather empties of audio, the Folder covers and empty sub-folders that
    would be all that's left of it: set aside with the edit (Undo restores them)."""
    folder: Path | None = None
    root = settings.library_dir.resolve()
    found: list[FileMove] = []
    for source in sources:
        if any(a not in leaving for a in moves.audio_files(source)):
            continue
        for path in moves.left_after(source, leaving) or []:
            folder = folder or set_aside.planned_folder()
            found.append(
                FileMove(
                    path,
                    folder / (path.relative_to(root) if path.is_relative_to(root) else path.name),
                )
            )
    return found


async def plan_gather(session: AsyncSession, album_id: int) -> GatherPlan | None:
    """What Gather would do to the album; None when there's no such album. Raises
    NotScatteredError when the album already sits in one folder."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return None
    if not album.scattered:
        raise NotScatteredError(NOT_SCATTERED)
    rows = list(
        await session.scalars(
            select(LibraryTrack)
            .where(LibraryTrack.album_key == album.key)
            .order_by(LibraryTrack.disc, LibraryTrack.track, LibraryTrack.path)
        )
    )
    if len({(r.album, r.album_artist) for r in rows}) > 1:
        return GatherPlan(None, 0, [], [], [], [EDIT_ALBUM_FIRST], Edit(LABEL))

    files = tuple(FileChange(r.id, relayout=True) for r in rows)
    first = await preview(Edit(LABEL, files))
    moving = [f for f in first.files if f.new_path != f.path]

    others: list[FileMove] = []
    for f in moving:
        others += [FileMove(s, f.new_path.with_suffix(s.suffix)) for s in moves.sidecars(f.path)]
    targets = list(dict.fromkeys(f.new_path.parent for f in moving))
    sources = list(dict.fromkeys(f.path.parent for f in moving if f.path.parent not in targets))
    used: set[Path] = set()
    for target in targets:
        if folder_cover_files(target):
            continue
        feeding = [f.path.parent for f in moving if f.new_path.parent == target]
        for source in dict.fromkeys(feeding):
            covers = [c for c in folder_cover_files(source) if c not in used and source != target]
            if covers:
                others.append(FileMove(covers[0], target / covers[0].name))
                used.add(covers[0])
                break

    leaving = {f.path for f in moving} | {m.src for m in others}
    aside = _set_aside(sources, leaving)
    leaving |= {m.src for m in aside}

    edit = Edit(
        LABEL,
        tuple(FileChange(f.track_id, relayout=True) for f in moving),
        moves=tuple(others + aside),
        prune_folders=True,
    )
    final: EditPreview = await preview(edit) if moving else first
    titles = {r.id: r.title for r in rows}
    left = [LeftBehind(s, names) for s in sources if (names := _contents(s, leaving))]
    into = Path(os.path.commonpath(targets)) if targets else None
    return GatherPlan(
        into=into,
        folder_count=len({f.path.parent for f in moving}),
        tracks=[
            TrackMove(f.track_id, titles.get(f.track_id), f.path, f.new_path, f.clash)
            for f in final.files
            if f.new_path != f.path
        ],
        others=[OtherMove(m.src, m.dst, m.clash) for m in final.moves[: len(others)]],
        left_behind=left,
        blocked=final.blocked,
        edit=edit,
    )


async def gather(session: AsyncSession, album_id: int) -> tuple[EditResult, list[LeftBehind]]:
    """Run the Gather. Raises NotScatteredError, EditRefused (blocked) or EditFailed (nothing
    moved). Returns the engine's result and the folders left behind with what's still in them."""
    plan = await plan_gather(session, album_id)
    if plan is None:
        raise EditRefused(ALBUM_GONE)
    if plan.blocked:
        raise EditRefused(plan.blocked[0])
    result = await apply(plan.edit)
    left = [
        LeftBehind(b.folder, names)
        for b in plan.left_behind
        if (names := _contents(b.folder, set()))
    ]
    return result, left


def relative(path: Path) -> str:
    """A path as the user knows it: relative to the music folder. Layout paths are resolved,
    Library paths aren't, so try both forms of the music folder."""
    for root in (settings.library_dir, settings.library_dir.resolve()):
        if path.is_relative_to(root):
            return str(path.relative_to(root))
    return str(path)
