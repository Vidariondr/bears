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
from contextlib import suppress
from pathlib import Path

import httpx
from sqlalchemy import select

from bears.core.db import async_session
from bears.core.files import atomic_move
from bears.core.library import mark_in_use, register_file, unmark_in_use
from bears.core.library.models import LibraryEditFile
from bears.core.navidrome_client import NavidromeClient, NavidromeError, navidrome_configured
from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags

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


def _still_as_written(path: Path, expected: TrackTags) -> bool:
    try:
        return path.is_file() and read_tags(path) == expected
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
            if not await asyncio.to_thread(_still_as_written, src, tags_from_json(row.after_tags)):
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
            await session.commit()
        unmark_in_use([src, dst])
