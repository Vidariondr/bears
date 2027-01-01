"""The Library scan and Bears' own writes: keeping the Library tables in step with the music
folder.

The scan stats every audio file and reads tags again only when a file's mtime or size differs
from the table (a full rescan reads them all). A file gone plus a new one with the same size and
tags, both seen by one scan, is the same track moved outside Bears: it keeps its id. Unreadable
audio files stay out of the tables and are listed in the scan state. Files another part of Bears
holds (`files_in_use`) are skipped. One scan at a time, in its own job lane, at startup, every
`library_scan_interval` seconds and on request; each one that finishes queues Getting tracklists
(`bears.core.library.tracklists`).

`register_file` / `forget_file` are how Bears' own writes reach the tables at once, recording the
new mtime and size, so the next scan doesn't take them for outside changes."""

import asyncio
import json
import logging
import os
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, fields
from datetime import UTC, datetime
from pathlib import Path

import mutagen
from mutagen.aiff import AIFF
from mutagen.wave import WAVE
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.db import async_session
from bears.core.jobs import JobCancelled, JobProgress, JobQueue, current_job
from bears.core.library.download_requests import cancel_for_track
from bears.core.library.grouping import AlbumTrack, album_artist_name, album_key_of, summarise_album
from bears.core.library.models import (
    LibraryAlbum,
    LibraryEdit,
    LibraryEditFile,
    LibraryScanState,
    LibraryTrack,
)
from bears.core.library.proposals import drop_stale_proposals
from bears.core.library.releases import settle_links, sync_links
from bears.core.library.tracklists import (
    register_tracklists_job,
    request_tracklists,
    tracklists_progress,
)
from bears.core.tags import AUDIO_EXTENSIONS, TrackTags, tags_of

logger = logging.getLogger(__name__)

SCAN_JOB = "library.scan"
_BATCH = 100  # files read (and committed) per step, so albums appear as the first scan reads

# --- Files in use -----------------------------------------------------------------------------

_in_use: Counter[str] = Counter()


def mark_in_use(paths: Iterable[Path]) -> None:
    """Keep the scan off these files (an edit in flight, a Pending move) until unmarked."""
    _in_use.update(str(p) for p in paths)


def unmark_in_use(paths: Iterable[Path]) -> None:
    for p in paths:
        _in_use[str(p)] -= 1
        if _in_use[str(p)] <= 0:
            del _in_use[str(p)]


@contextmanager
def files_in_use(paths: Iterable[Path]) -> Iterator[None]:
    paths = list(paths)
    mark_in_use(paths)
    try:
        yield
    finally:
        unmark_in_use(paths)


# --- Reading one file -------------------------------------------------------------------------

_TAG_FIELDS = [f.name for f in fields(TrackTags)]
_LIST_FIELDS = {"artists", "album_artists", "genre"}


@dataclass(frozen=True)
class _FileRead:
    size: int
    mtime_ns: int
    tags: TrackTags
    format: str
    bitrate: int | None
    length: float | None


def _read_file(path: Path) -> _FileRead | None:
    """The file's stat, tags and audio info; None when it isn't audio mutagen can read. WAV and
    AIFF have no tag interface, so they come back untagged rather than unreadable."""
    try:
        stat = path.stat()
        audio = mutagen.File(path, easy=True)
    except Exception:
        return None
    if audio is None or getattr(audio, "info", None) is None:
        return None
    tags = TrackTags() if isinstance(audio, (WAVE, AIFF)) else tags_of(audio)
    return _FileRead(
        size=stat.st_size,
        mtime_ns=stat.st_mtime_ns,
        tags=tags,
        format=path.suffix.lower().lstrip("."),
        bitrate=getattr(audio.info, "bitrate", None) or None,
        length=getattr(audio.info, "length", None),
    )


def _listed(value: str | None) -> tuple[str, ...] | None:
    """A list column (JSON array) as `TrackTags` holds it."""
    return tuple(json.loads(value)) if value is not None else None


def _tags_of_row(row: LibraryTrack) -> TrackTags:
    values = {name: getattr(row, name) for name in _TAG_FIELDS}
    for name in _LIST_FIELDS:
        values[name] = _listed(values[name])
    return TrackTags(**values)


def _content_of_row(row: LibraryTrack) -> tuple:
    return (_tags_of_row(row), row.format, row.bitrate, row.length)


def _apply(row: LibraryTrack, path: Path, read: _FileRead) -> None:
    row.path = str(path)
    row.size, row.mtime_ns = read.size, read.mtime_ns
    for name in _TAG_FIELDS:
        value = getattr(read.tags, name)
        if name in _LIST_FIELDS and value is not None:
            value = json.dumps(list(value))
        setattr(row, name, value)
    row.format, row.bitrate, row.length = read.format, read.bitrate, read.length
    row.album_key = album_key_of(read.tags)
    row.scanned_at = datetime.now(UTC)


# --- Albums -----------------------------------------------------------------------------------


async def _refresh_albums(session: AsyncSession, keys: Iterable[str]) -> None:
    """Rebuild the album rows of these keys from their tracks; an album with none is deleted."""
    keys = sorted(set(keys))
    for start in range(0, len(keys), 500):
        chunk = keys[start : start + 500]
        tracks: dict[str, list[AlbumTrack]] = {key: [] for key in chunk}
        rows = await session.execute(
            select(
                LibraryTrack.album_key,
                LibraryTrack.path,
                LibraryTrack.disc,
                LibraryTrack.album,
                LibraryTrack.album_artist,
                LibraryTrack.album_artists,
                LibraryTrack.artist,
                LibraryTrack.artists,
                LibraryTrack.year,
                LibraryTrack.album_comment,
            ).where(LibraryTrack.album_key.in_(chunk))
        )
        for row in rows:
            names = TrackTags(
                album_artist=row.album_artist,
                album_artists=_listed(row.album_artists),
                artist=row.artist,
                artists=_listed(row.artists),
            )
            tracks[row.album_key].append(
                AlbumTrack(
                    row.path,
                    row.disc,
                    row.album,
                    album_artist_name(names),
                    row.year,
                    row.album_comment,
                )
            )
        albums = {
            album.key: album
            for album in (
                await session.execute(select(LibraryAlbum).where(LibraryAlbum.key.in_(chunk)))
            ).scalars()
        }
        for key, album_tracks in tracks.items():
            album = albums.get(key)
            if not album_tracks:
                if album is not None:
                    await session.delete(album)
                continue
            if album is None:
                album = LibraryAlbum(key=key)
                session.add(album)
            summary = summarise_album(album_tracks)
            album.album, album.album_artist, album.year = (
                summary.album,
                summary.album_artist,
                summary.year,
            )
            album.album_comment = summary.album_comment
            album.track_count = summary.track_count
            album.scattered = summary.scattered_folders is not None
            album.scattered_folders = (
                json.dumps(summary.scattered_folders) if summary.scattered_folders else None
            )
        await session.flush()
        await sync_links(session, chunk)
        await drop_stale_proposals(session, chunk)


# --- Bears' own writes ------------------------------------------------------------------------


async def register_file(path: Path, moved_from: Path | None = None) -> int | None:
    """Record the file Bears just wrote (or moved here from `moved_from`, keeping its track id)
    with its current tags, mtime and size. Returns the track id; None if the file can't be read,
    which also forgets it."""
    (track_id,) = await register_files([(path, moved_from)])
    return track_id


async def register_files(files: Sequence[tuple[Path, Path | None]]) -> list[int | None]:
    """`register_file` for several files (path, moved_from) at once, in one transaction. A hand
    Release link follows an album whose tracks all moved to one new album key only when they
    are registered together like this: one at a time, the album looks split."""
    reads = [await asyncio.to_thread(_read_file, path) for path, _ in files]
    ids: list[int | None] = []
    left: dict[str, set[int]] = {}
    async with async_session() as session:
        for (path, moved_from), read in zip(files, reads, strict=True):
            row = await _row_at(session, path)
            if row is None and moved_from is not None:
                row = await _row_at(session, moved_from)
            if read is None:
                if row is not None:
                    left.setdefault(row.album_key, set()).add(row.id)
                    await _delete_track(session, row)
                    await session.flush()
                    await _refresh_albums(session, [row.album_key])
                ids.append(None)
                continue
            old_key = row.album_key if row is not None else None
            if row is None:
                row = LibraryTrack()
                session.add(row)
            _apply(row, path, read)
            await session.flush()
            await _refresh_albums(session, {row.album_key, old_key} - {None})
            if old_key is not None and old_key != row.album_key:
                left.setdefault(old_key, set()).add(row.id)
            ids.append(row.id)
        if left:
            await settle_links(session, left)
        await session.commit()
    return ids


async def forget_file(path: Path) -> None:
    """Drop the file Bears just removed from the tables (and its album, if now empty)."""
    async with async_session() as session:
        row = await _row_at(session, path)
        if row is None:
            return
        key = row.album_key
        await _delete_track(session, row)
        await session.flush()
        await _refresh_albums(session, [key])
        await settle_links(session, {key: {row.id}})
        await session.commit()


async def _delete_track(session: AsyncSession, row: LibraryTrack) -> None:
    """Drop a track that's gone, with its edit history: its rows of every edit, and an edit
    left with no file at all, and its open Download request. No tombstones (Library ticket 10,
    point 10)."""
    await cancel_for_track(session, row.id)
    edit_ids = set(
        (
            await session.execute(
                select(LibraryEditFile.edit_id).where(LibraryEditFile.track_id == row.id)
            )
        ).scalars()
    )
    await session.execute(delete(LibraryEditFile).where(LibraryEditFile.track_id == row.id))
    for edit_id in edit_ids:
        left = await session.scalar(select(func.count()).where(LibraryEditFile.edit_id == edit_id))
        if not left:
            await session.execute(delete(LibraryEdit).where(LibraryEdit.id == edit_id))
    await session.delete(row)


async def _row_at(session: AsyncSession, path: Path) -> LibraryTrack | None:
    return (
        await session.execute(select(LibraryTrack).where(LibraryTrack.path == str(path)))
    ).scalar_one_or_none()


# --- The scan ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class ScanSummary:
    added: int
    removed: int
    changed: int
    unreadable: int
    unreadable_paths: list[str]


def _walk(root: Path) -> dict[str, tuple[int, int]]:
    """Every audio file under `root` (hidden ones aside): path -> (size, mtime_ns)."""
    found: dict[str, tuple[int, int]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            if name.startswith(".") or Path(name).suffix.lower() not in AUDIO_EXTENSIONS:
                continue
            path = os.path.join(dirpath, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            found[path] = (stat.st_size, stat.st_mtime_ns)
    return found


def _read_batch(paths: list[str]) -> list[tuple[str, _FileRead | None]]:
    return [(p, _read_file(Path(p))) for p in paths]


async def _scan_state(session: AsyncSession) -> LibraryScanState:
    state = await session.get(LibraryScanState, 1)
    if state is None:
        state = LibraryScanState(id=1, unreadable_paths="[]")
        session.add(state)
    return state


async def scan_library(full: bool = False) -> ScanSummary:
    """Bring the Library tables in step with the music folder (see the module docstring). Inside
    a job it reports progress and stops when cancelled."""
    job = current_job()
    root = settings.library_dir
    if not root.is_dir():
        # Never take a missing mount for an empty library: that would drop every track.
        raise FileNotFoundError(f"music folder not found: {root}")

    async with async_session() as session:
        (await _scan_state(session)).started_at = datetime.now(UTC)
        await session.commit()
        known = {
            path: (track_id, size, mtime_ns)
            for track_id, path, size, mtime_ns in await session.execute(
                select(LibraryTrack.id, LibraryTrack.path, LibraryTrack.size, LibraryTrack.mtime_ns)
            )
        }

    on_disk = await asyncio.to_thread(_walk, root)
    on_disk = {p: v for p, v in on_disk.items() if p not in _in_use}
    to_read = [p for p, stat in on_disk.items() if full or p not in known or known[p][1:] != stat]
    gone_ids = {known[p][0] for p in known if p not in on_disk and p not in _in_use}

    total = len(on_disk)
    done = total - len(to_read)
    job.report(done, total, f"{done:,} / {total:,} files")
    added = changed = 0
    unreadable: list[str] = []
    # The tracks (by id) that left each album key during this scan, for `settle_links`.
    left: dict[str, set[int]] = defaultdict(set)

    for start in range(0, len(to_read), _BATCH):
        if job.cancelled:
            raise JobCancelled
        batch = await asyncio.to_thread(_read_batch, to_read[start : start + _BATCH])
        async with async_session() as session:
            touched: set[str] = set()
            for path, read in batch:
                row = await _row_at(session, Path(path))
                if read is None:
                    unreadable.append(path)
                    if row is not None:
                        gone_ids.add(row.id)
                    continue
                if row is None:
                    row = await _moved_track(session, gone_ids, read)
                    if row is not None:
                        gone_ids.discard(row.id)
                        changed += 1
                    else:
                        row = LibraryTrack()
                        session.add(row)
                        added += 1
                elif _content_of_row(row) != (read.tags, read.format, read.bitrate, read.length):
                    changed += 1
                old_key = row.album_key
                if old_key:
                    touched.add(old_key)
                _apply(row, Path(path), read)
                touched.add(row.album_key)
                if old_key and old_key != row.album_key:
                    left[old_key].add(row.id)
            await session.flush()
            await _refresh_albums(session, touched)
            await session.commit()
        done += len(batch)
        job.report(done, total, f"{done:,} / {total:,} files")

    async with async_session() as session:
        removed = 0
        touched = set()
        for start in range(0, len(ids := sorted(gone_ids)), 500):
            rows = (
                await session.execute(
                    select(LibraryTrack).where(LibraryTrack.id.in_(ids[start : start + 500]))
                )
            ).scalars()
            for row in rows:
                # Registered by Bears since the walk, or held now: not gone.
                if row.path in _in_use or (row.path not in unreadable and Path(row.path).exists()):
                    continue
                touched.add(row.album_key)
                left[row.album_key].add(row.id)
                await _delete_track(session, row)
                removed += 1
        await session.flush()
        await _refresh_albums(session, touched)
        await settle_links(session, left)

        state = await _scan_state(session)
        state.finished_at = datetime.now(UTC)
        state.added, state.removed, state.changed = added, removed, changed
        state.unreadable, state.unreadable_paths = len(unreadable), json.dumps(sorted(unreadable))
        state.first_scan_done = True
        await session.commit()
    return ScanSummary(added, removed, changed, len(unreadable), sorted(unreadable))


async def _moved_track(
    session: AsyncSession, gone_ids: set[int], read: _FileRead
) -> LibraryTrack | None:
    """A track whose file this scan found gone, with the same size and tags as `read`."""
    if not gone_ids:
        return None
    candidates = (
        await session.execute(
            select(LibraryTrack).where(
                LibraryTrack.id.in_(gone_ids), LibraryTrack.size == read.size
            )
        )
    ).scalars()
    for row in candidates:
        if _tags_of_row(row) == read.tags:
            return row
    return None


def register_scan_job(queue: JobQueue) -> None:
    """The scan job, and the Getting tracklists job each finished scan queues."""

    async def run_scan_job(payload: dict) -> None:
        await scan_library(full=bool(payload.get("full")))
        await request_tracklists(queue)

    queue.register(SCAN_JOB, run_scan_job, lane=SCAN_JOB)
    register_tracklists_job(queue)


async def request_scan(queue: JobQueue, full: bool = False) -> tuple[str, bool]:
    """Queue a Library scan; a no-op while one is queued or running. Returns the scan's job id
    and whether this call started it."""
    active = await queue.active_job(SCAN_JOB)
    if active is not None:
        return active.id, False
    return await queue.enqueue(SCAN_JOB, {"full": full}), True


async def scan_on_schedule(queue: JobQueue, interval: float) -> None:
    """Scan now, then every `interval` seconds (0: only now)."""
    while True:
        try:
            await request_scan(queue)
        except Exception:
            logger.exception("could not queue the Library scan")
        if interval <= 0:
            return
        await asyncio.sleep(interval)


@dataclass(frozen=True)
class ScanStatus:
    running: bool
    progress: JobProgress | None
    started_at: datetime | None
    finished_at: datetime | None
    added: int
    removed: int
    changed: int
    unreadable: int
    unreadable_paths: list[str]
    first_scan_done: bool
    # Getting tracklists' albums done / total while it is queued or running; None otherwise.
    tracklists: JobProgress | None = None


async def scan_status(queue: JobQueue) -> ScanStatus:
    """The last scan's summary, and whether one is queued or running (with its progress)."""
    active = await queue.active_job(SCAN_JOB)
    async with async_session() as session:
        state = await session.get(LibraryScanState, 1)
    return ScanStatus(
        running=active is not None,
        progress=queue.progress(active.id) if active is not None else None,
        started_at=state.started_at if state else None,
        finished_at=state.finished_at if state else None,
        added=state.added if state else 0,
        removed=state.removed if state else 0,
        changed=state.changed if state else 0,
        unreadable=state.unreadable if state else 0,
        unreadable_paths=json.loads(state.unreadable_paths) if state else [],
        first_scan_done=state.first_scan_done if state else False,
        tracklists=await tracklists_progress(queue),
    )
