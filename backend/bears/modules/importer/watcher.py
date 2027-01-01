"""Polls the import folder for newly-arrived, fully-written audio files and hands each one to
the `importer.match` job. Polling (not inotify/watchdog) keeps this in the same "no extra
deps, in-process" style as `core.jobs.JobQueue`, and naturally handles files that were already
sitting in the folder before the app started."""

import asyncio
import logging
import uuid
from pathlib import Path

from sqlalchemy import select, update

from bears.config import settings
from bears.core.db import async_session
from bears.core.jobs import JobQueue
from bears.core.library.download_requests import request_for_import_path
from bears.core.tags import AUDIO_EXTENSIONS, read_tags
from bears.modules.importer import album_accept, album_cover, chosen_cover
from bears.modules.importer.folder_albums import IncomingFile, group_by_folder
from bears.modules.importer.matcher import MATCH_JOB
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.rejected_area import is_ignored, purge_expired
from bears.modules.importer.status import TERMINAL_STATUSES, IncomingStatus

logger = logging.getLogger(__name__)


class ImportWatcher:
    def __init__(self, job_queue: JobQueue, poll_interval: float = 5.0) -> None:
        self._job_queue = job_queue
        self._poll_interval = poll_interval
        self._task: asyncio.Task | None = None
        self._last_seen_size: dict[Path, int] = {}
        self._poll_lock = asyncio.Lock()
        # Grouping runs on the first poll (rows from before a restart) and after any poll that
        # noticed a new file, so an album still being copied grows as its files settle.
        self._grouped = False

    async def _known_source_paths(self) -> set[str]:
        """Only rows still in flight count as "known" — once a path's row reaches a terminal
        status (accepted/rejected/missing), a file reappearing at that same path (e.g. a
        re-download with the same name, or the same fixture dropped in again) must be treated
        as a new import, not silently skipped forever."""
        async with async_session() as session:
            result = await session.execute(
                select(PendingImport.source_path).where(
                    PendingImport.status.notin_(TERMINAL_STATUSES)
                )
            )
            return set(result.scalars())

    async def poll_once(self) -> None:
        """Safe to call concurrently (background loop vs. manual rescan) — the lock serializes
        the check-then-create sequence so the same settled file can't be enqueued twice."""
        async with self._poll_lock:
            await self._poll_once_locked()

    async def _poll_once_locked(self) -> None:
        import_dir = settings.import_dir
        if not import_dir.is_dir():
            return

        known = await self._known_source_paths()
        seen_this_poll: set[Path] = set()
        noticed = False

        for path in sorted(import_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in AUDIO_EXTENSIONS:
                continue
            if is_ignored(import_dir, path):
                continue  # the rejected area (and any other dot-directory)
            seen_this_poll.add(path)
            if str(path) in known:
                continue

            try:
                size = path.stat().st_size
            except OSError:
                continue

            previous_size = self._last_seen_size.get(path)
            self._last_seen_size[path] = size
            if previous_size != size:
                continue  # still being written (or just arrived) — wait for it to settle

            await self._create_pending_import(path)
            noticed = True

        # Drop size-tracking state for files that disappeared (moved/deleted/accepted).
        for path in list(self._last_seen_size):
            if path not in seen_this_poll:
                del self._last_seen_size[path]

        if noticed or not self._grouped:
            await self._group_by_folder(import_dir)
            self._grouped = True
        await self._mark_missing_files()
        purge_expired(import_dir)
        await self._prune_chosen_covers()

    async def _group_by_folder(self, import_dir: Path) -> None:
        """Puts the in-flight Incoming tracks that arrived in one folder into that folder's
        Incoming album (`folder_albums.group_by_folder`), creating it when it has none yet.
        Requested files never join (they already know where they go), and neither do members
        of an Incoming album grouped by hand, nor tracks taken out of an album or broken up
        from one (its state's `left_out`). Membership is never taken away here."""
        async with async_session() as session:
            rows = list(
                (
                    await session.execute(
                        select(PendingImport).where(
                            PendingImport.status.notin_(TERMINAL_STATUSES),
                            PendingImport.download_request_id.is_(None),
                        )
                    )
                ).scalars()
            )
            # Taken out of an album or broken up from one: they stay single.
            left_out = album_accept.left_out_ids(
                list(
                    (
                        await session.execute(
                            select(IncomingAlbum).where(
                                IncomingAlbum.state_json.contains('"left_out"')
                            )
                        )
                    ).scalars()
                )
            )
            rows = [row for row in rows if row.id not in left_out]
            album_ids = {row.incoming_album_id for row in rows if row.incoming_album_id}
            albums = {
                album.id: album
                for album in (
                    await session.execute(
                        select(IncomingAlbum).where(IncomingAlbum.id.in_(album_ids))
                    )
                ).scalars()
            }
            by_path = {
                Path(row.source_path): row
                for row in rows
                if row.incoming_album_id is None
                or albums.get(row.incoming_album_id) is None
                or albums[row.incoming_album_id].folder is not None
            }
            files = [
                IncomingFile(path=path, disc=_disc_tag(path))
                for path in by_path
                if path.parent != import_dir
            ]
            changed = False
            for folder, paths in group_by_folder(import_dir, files).items():
                members = [by_path[path] for path in paths]
                album = next(
                    (
                        albums[m.incoming_album_id]
                        for m in members
                        if m.incoming_album_id in albums
                        and albums[m.incoming_album_id].folder == str(folder)
                    ),
                    None,
                )
                if album is None:
                    album = IncomingAlbum(id=str(uuid.uuid4()), folder=str(folder))
                    session.add(album)
                    albums[album.id] = album
                for member in members:
                    if member.incoming_album_id != album.id:
                        member.incoming_album_id = album.id
                        changed = True
            if changed:
                await session.commit()

    async def _prune_chosen_covers(self) -> None:
        """A stored Chosen cover lives as long as its Incoming track can still be accepted:
        while in flight, or rejected with the file still in the rejected area (Undo can bring it
        back). Once the file is purged or gone, so is the cover. Accept removes its own. An
        Incoming album's Chosen cover lives as long as any of its members could."""
        stored = chosen_cover.stored_ids()
        if not stored:
            return
        albums = {
            album_id: key
            for key in stored
            if (album_id := album_cover.album_of_store_id(key)) is not None
        }
        async with async_session() as session:
            result = await session.execute(
                select(PendingImport).where(
                    PendingImport.id.in_(stored) | PendingImport.incoming_album_id.in_(list(albums))
                )
            )
            live = [
                pending
                for pending in result.scalars()
                if pending.status not in TERMINAL_STATUSES
                or (
                    pending.status == IncomingStatus.REJECTED
                    and pending.rejected_path is not None
                    and Path(pending.rejected_path).is_file()
                )
            ]
        keep = {p.id for p in live} | {
            albums[p.incoming_album_id] for p in live if p.incoming_album_id in albums
        }
        for key in stored - keep:
            chosen_cover.remove(key)

    async def _mark_missing_files(self) -> None:
        """A row whose source file vanished without going through accept/reject (e.g. the user
        deleted it by hand) must stop showing up as awaiting review."""
        async with async_session() as session:
            result = await session.execute(
                select(PendingImport.id, PendingImport.source_path).where(
                    PendingImport.status.notin_(TERMINAL_STATUSES)
                )
            )
            gone = [pending_id for pending_id, path in result if not Path(path).exists()]
            if not gone:
                return
            # Accept and Reject move the file before they commit: one that committed since the
            # read above is kept, not overwritten with "missing" (#42).
            await session.execute(
                update(PendingImport)
                .where(PendingImport.id.in_(gone), PendingImport.status.notin_(TERMINAL_STATUSES))
                .values(status=IncomingStatus.MISSING)
            )
            await session.commit()

    async def _create_pending_import(self, path: Path) -> None:
        pending_id = str(uuid.uuid4())
        # A file the downloader fetched for a Download request is linked to it, so the importer
        # can offer what was asked for (a Replacement Candidate, a pinned Library Candidate).
        async with async_session() as session:
            request = await request_for_import_path(path, session)
            session.add(
                PendingImport(
                    id=pending_id,
                    source_path=str(path),
                    status=IncomingStatus.SCANNING,
                    download_request_id=request.id if request is not None else None,
                )
            )
            await session.commit()
        await self._job_queue.enqueue(
            MATCH_JOB, {"pending_import_id": pending_id, "source_path": str(path)}
        )
        logger.info("new import detected: %s", path)

    async def _loop(self) -> None:
        while True:
            try:
                await self.poll_once()
            except Exception:
                logger.exception("import watcher poll failed")
            await asyncio.sleep(self._poll_interval)

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass


def _disc_tag(path: Path) -> int | None:
    """The file's disc tag, for grouping sibling disc folders; None when unreadable."""
    try:
        return read_tags(path).disc
    except Exception:
        return None
