"""Pending moves: a Library edit that retags a file and changes where it belongs retags now and
moves only once Navidrome has rescanned in between (the retag + move landmine,
`docs/navidrome-pid.md`).

One runner works through every Pending move: it waits for any running Navidrome scan to end,
starts one, polls `getScanStatus` every `POLL_SECONDS` until it is done, then moves the files
that were retagged before that scan started, and starts one more scan for the moves. Navidrome
unreachable: it retries every `RETRY_SECONDS`, and the edit history shows "waiting for
Navidrome". Pending moves are rows of the edit history, so they survive a restart
(`resume_pending_moves`)."""

import asyncio
import json
import logging
import os
from contextlib import suppress
from dataclasses import fields, replace
from pathlib import Path

import httpx
from sqlalchemy import select

from bears.config import settings
from bears.core.covers import folder_cover_files
from bears.core.db import async_session
from bears.core.files import atomic_move
from bears.core.library import mark_in_use, register_file, unmark_in_use
from bears.core.library.models import LibraryEdit, LibraryEditFile
from bears.core.navidrome_client import NavidromeClient, NavidromeError, navidrome_configured
from bears.core.tags import AUDIO_EXTENSIONS, TrackTags, UnsupportedTagFormatError, read_tags

logger = logging.getLogger(__name__)

POLL_SECONDS = 2.0
RETRY_SECONDS = 60.0

PENDING = "pending_move"
DONE = "done"
NOT_MOVED = "not_moved"
CHANGED_OUTSIDE = "not moved: changed outside Bears"
TARGET_TAKEN = "not moved: another file is already there"

_task: asyncio.Task | None = None
_waiting = False


def tags_from_json(text: str) -> TrackTags:
    values = json.loads(text)
    return TrackTags(**{k: tuple(v) if isinstance(v, list) else v for k, v in values.items()})


def unrecorded(text: str) -> set[str]:
    """The TrackTags fields an edit-history record lacks: added to Bears after it was made."""
    return {f.name for f in fields(TrackTags)} - set(json.loads(text))


def matches_record(tags: TrackTags | None, text: str) -> bool:
    """Whether a file's tags are the recorded ones, in the fields the record has."""
    if tags is None:
        return False
    return replace(tags, **dict.fromkeys(unrecorded(text))) == tags_from_json(text)


# --- Companions: the files that go where a track goes -------------------------------------------

SIDECAR = "sidecar"  # `Title.lrc` beside `Title.flac`: always goes with its track
COVER = "cover"  # a Folder cover: goes only once no audio is left in its folder
# A Folder cover or empty sub-folder that would be all that's left of a folder the edit empties:
# set aside with the edit (Undo restores it), so the folder is pruned rather than left behind as
# a Leftover folder. Like COVER, only once no audio is left in its folder.
ASIDE = "aside"
# The companions the edit history records as moves, so Undo puts them back exactly (sidecars are
# found again by the Undo itself: they sit beside the track it moves back).
RECORDED = (COVER, ASIDE)


def sidecars(track: Path) -> list[Path]:
    """Files next to the track with its file name and another extension, audio aside."""
    if not track.parent.is_dir():
        return []
    return sorted(
        p
        for p in track.parent.iterdir()
        if p != track
        and p.stem == track.stem
        and p.suffix.lower() not in AUDIO_EXTENSIONS
        and p.is_file()
    )


def relocate(src: Path, dst: Path) -> None:
    """Move a file, or an empty folder (made at `dst`, removed at `src`): how an edit moves
    what it sets aside, file by file, so it works across filesystems too."""
    if src.is_dir() and not src.is_symlink():
        dst.mkdir(parents=True)
        try:
            src.rmdir()
        except OSError:
            dst.rmdir()
            raise
    else:
        atomic_move(src, dst)


def audio_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [p for p in folder.iterdir() if p.suffix.lower() in AUDIO_EXTENSIONS and p.is_file()]


def left_after(folder: Path, gone: set[Path]) -> list[Path] | None:
    """When the files in `gone` have left `folder`: what would still be there, if that is only
    its Folder covers and empty sub-folders (the covers, and each empty folder with nothing in
    it, deepest first); None when anything else would stay (audio, any other file)."""
    if not folder.is_dir():
        return None
    covers = set(folder_cover_files(folder))
    left: list[Path] = []
    empty: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(folder):
        here = Path(dirpath)
        if any(os.path.islink(here / d) for d in dirnames):
            return None
        for name in filenames:
            path = here / name
            if path in gone:
                continue
            if path not in covers:
                return None
            left.append(path)
        if here != folder and not dirnames and not filenames:
            empty.append(here)
    return sorted(left) + sorted(empty, key=lambda p: len(p.parts), reverse=True)


def carry(companions: list[tuple[Path, Path, str]]) -> list[tuple[Path, Path, str]]:
    """Move each companion that can go now: one whose file is gone, whose target is taken, or (a
    Folder cover, or one to set aside) whose folder still holds audio stays where it is; a
    folder to set aside goes only while it is empty. Returns the moves made; a failed move
    raises, after the ones before it."""
    moved = []
    for src, dst, kind in companions:
        if not src.exists() or dst.exists():
            continue
        if kind in RECORDED and audio_files(src.parent):
            continue
        if src.is_dir() and any(src.iterdir()):
            continue
        relocate(src, dst)
        moved.append((src, dst, kind))
    return moved


def prune(folders: set[Path]) -> list[Path]:
    """Delete each of these folders that is completely empty, then each parent that becomes
    empty, never the music folder itself or anything outside it. Returns the deleted ones."""
    root = settings.library_dir.resolve()
    removed: list[Path] = []
    for start in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        folder = start
        while folder != root and folder.is_relative_to(root) and folder.is_dir():
            try:
                folder.rmdir()
            except OSError:
                break  # not empty
            removed.append(folder)
            folder = folder.parent
    return removed


def waiting_for_navidrome() -> bool:
    """Whether Pending moves are held up because Navidrome can't be reached."""
    return _waiting


def kick() -> None:
    """Make sure the runner is working through the Pending moves."""
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_run())


async def settled() -> None:
    """Wait until the runner has nothing left to move (or gave up for now)."""
    while _task is not None and not _task.done():
        await asyncio.wait({_task})


async def stop() -> None:
    global _task, _waiting
    if _task is not None:
        _task.cancel()
        with suppress(asyncio.CancelledError):
            await _task
    _task, _waiting = None, False


async def resume_pending_moves() -> None:
    """At startup: keep the scan off every Pending move's files again and resume the runner."""
    async with async_session() as session:
        rows = list(
            (
                await session.execute(
                    select(LibraryEditFile).where(LibraryEditFile.outcome == PENDING)
                )
            ).scalars()
        )
    if rows:
        mark_in_use(Path(p) for row in rows for p in (row.after_path, row.move_to) if p)
        kick()


async def _pending_ids() -> list[int]:
    async with async_session() as session:
        return list(
            (
                await session.execute(
                    select(LibraryEditFile.id)
                    .where(LibraryEditFile.outcome == PENDING)
                    .order_by(LibraryEditFile.id)
                )
            ).scalars()
        )


async def _run() -> None:
    global _waiting
    while ids := await _pending_ids():
        if not navidrome_configured():
            await _move(ids)
            continue
        client = NavidromeClient()
        try:
            await _until_idle(client)
            # Only files retagged before this scan starts are safe to move after it.
            ids = await _pending_ids()
            await client.start_scan()
            await asyncio.sleep(POLL_SECONDS)
            await _until_idle(client)
        except (httpx.HTTPError, NavidromeError, KeyError, ValueError):
            logger.warning("Navidrome can't be reached; Pending moves wait", exc_info=True)
            _waiting = True
            await asyncio.sleep(RETRY_SECONDS)
            continue
        _waiting = False
        await _move(ids)
        try:
            await client.start_scan()
        except Exception:
            logger.warning("Navidrome rescan after Pending moves failed (non-fatal)", exc_info=True)


async def _until_idle(client: NavidromeClient) -> None:
    while (await client.get_scan_status()).scanning:
        await asyncio.sleep(POLL_SECONDS)


def _still_as_written(path: Path, recorded: str) -> bool:
    try:
        return path.is_file() and matches_record(read_tags(path), recorded)
    except (UnsupportedTagFormatError, OSError):
        return False


async def _move(ids: list[int]) -> None:
    """Move each Pending move's file, unless it changed outside Bears since the retag."""
    for row_id in ids:
        async with async_session() as session:
            row = await session.get(LibraryEditFile, row_id)
            if row is None or row.outcome != PENDING or row.move_to is None:
                continue
            src, dst = Path(row.after_path), Path(row.move_to)
            if not await asyncio.to_thread(_still_as_written, src, row.after_tags):
                row.outcome, row.note = NOT_MOVED, CHANGED_OUTSIDE
            elif dst.exists():
                row.outcome, row.note = NOT_MOVED, TARGET_TAKEN
            else:
                try:
                    await asyncio.to_thread(atomic_move, src, dst)
                except OSError:
                    logger.exception("Pending move %s -> %s failed", src, dst)
                    row.outcome, row.note = NOT_MOVED, "not moved: the move failed"
                else:
                    await register_file(dst, moved_from=src)
                    row.outcome, row.after_path, row.move_to = DONE, str(dst), None
                    stat = dst.stat()
                    row.after_size, row.after_mtime_ns = stat.st_size, stat.st_mtime_ns
                    await _carry_companions(session, row, src)
            await session.commit()
        unmark_in_use([src, dst])


async def _carry_companions(session, row: LibraryEditFile, src: Path) -> None:
    """After a Pending move: its sidecars (and Folder cover) follow, and the folder it left is
    deleted when the edit prunes and nothing is left in it. Never fails the move."""
    companions = [(Path(a), Path(b), kind) for a, b, kind in json.loads(row.companions or "[]")]
    row.companions = None
    try:
        carried = await asyncio.to_thread(carry, companions)
        edit = await session.get(LibraryEdit, row.edit_id)
        if edit is None:
            return
        recorded = [[str(a), str(b)] for a, b, kind in carried if kind in RECORDED]
        if recorded:  # so Undo moves them back
            edit.file_moves = json.dumps(json.loads(edit.file_moves or "[]") + recorded)
        if edit.prune_folders:
            await asyncio.to_thread(prune, {src.parent} | {a.parent for a, _, _ in carried})
    except OSError:
        logger.exception("files beside %s didn't follow its Pending move", src)
