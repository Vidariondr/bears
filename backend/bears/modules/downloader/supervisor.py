"""The downloader supervisor: runs the admitted requests, up to the Downloads at once setting at a
time (read each round, so a change applies as soon as a slot frees).

The job queue runs one job at a time per lane, so the `download.request` handler only admits a
request (`admit.py`) and this loop, started with the app, does the downloading. Each request
tries the Download sources in the order the setting gives (`SOURCES`,
`user_settings.source_order`), moving to the next when one runs out, and ends sent (the file is
in the import folder), failed or cancelled. A request that reaches YouTube waits for the user's Pick
without holding a slot; the Pick queues it again.

The state lives in the downloader's tables, so after a restart every unfinished request picks up
again, running ones first, each starting its current step over (a Soulseek transfer slskd still
has is picked up where it is). Stopping the supervisor leaves the running requests as they are
for that. Cancellation is checked between steps and on each progress poll
(`steps.check_cancelled`)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path

from sqlalchemy import case, select

from bears.core import db
from bears.core.library import download_requests
from bears.core.library.models import DownloadRequest
from bears.modules.downloader import clock, delivery, soulseek, store, user_settings, youtube
from bears.modules.downloader.models import (
    CANCELLED,
    FAILED,
    FINISHED,
    QUEUED,
    RAN_OUT,
    SENT,
    WAITING,
    DownloaderRequest,
)
from bears.modules.downloader.steps import (
    Cancelled,
    Downloaded,
    SourceResult,
    Waiting,
    check_cancelled,
)
from bears.modules.downloader.store import Target

log = logging.getLogger(__name__)

# How often the loop looks for new or cancelled requests when nothing wakes it.
_IDLE_S = 2.0

# Each Download source's step: run the request on it until it has a file or runs out.
Source = Callable[[Target], Awaitable[SourceResult]]
SOURCES: dict[str, Source] = {soulseek.SOURCE: soulseek.run, youtube.SOURCE: youtube.run}


class Supervisor:
    def __init__(self) -> None:
        self._running: dict[int, asyncio.Task] = {}
        self._loop_task: asyncio.Task | None = None
        self._wake = asyncio.Event()

    # --- Starting and stopping ---------------------------------------------------------------

    def start(self) -> None:
        global _active
        _active = self
        self._wake = asyncio.Event()
        self._loop_task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """Stop the loop and every running request, leaving them to pick up at the next start."""
        global _active
        if _active is self:
            _active = None
        tasks = [t for t in (self._loop_task, *self._running.values()) if t is not None]
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task
        self._running.clear()
        self._loop_task = None

    def wake(self) -> None:
        """Look for work now (a request was admitted or cancelled)."""
        self._wake.set()

    # --- The loop ----------------------------------------------------------------------------

    async def _loop(self) -> None:
        while True:
            try:
                await self._tick()
            except Exception:
                log.exception("The downloader supervisor's round failed")
            await self._idle()

    async def _idle(self) -> None:
        sleeper = asyncio.ensure_future(clock.sleep(_IDLE_S))
        waker = asyncio.ensure_future(self._wake.wait())
        try:
            await asyncio.wait({sleeper, waker}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in (sleeper, waker):
                task.cancel()
            self._wake.clear()

    async def _tick(self) -> None:
        waiting = await _waiting_rows()
        for row in waiting:
            if row.id in self._running:
                continue
            if await download_requests.is_cancelled(row.download_request_id):
                await store.finish(row.id, CANCELLED)
                continue
            if row.state in WAITING:
                continue
            # Read again before each start: the setting may have been lowered meanwhile.
            if len(self._running) >= await user_settings.downloads_at_once():
                continue
            task = asyncio.create_task(self._run(row.id))
            self._running[row.id] = task
            task.add_done_callback(lambda _t, row_id=row.id: self._done(row_id))

    def _done(self, row_id: int) -> None:
        self._running.pop(row_id, None)
        self._wake.set()

    # --- One request -------------------------------------------------------------------------

    async def _run(self, row_id: int) -> None:
        row = await store.get(row_id)
        # Finished or waiting (for a pick, or after running out) meanwhile: the round's rows were
        # read before a running one ended (a waiting one would otherwise start over on the
        # current source order).
        if row is None or row.state in FINISHED or row.state in WAITING:
            return
        target = store.target(row)
        try:
            if await _resume_sending(target):
                return
            await check_cancelled(target)
            await _run_sources(target, row.source_index)
        except Cancelled:
            await store.finish(row_id, CANCELLED)
        except Exception:
            log.exception("Download %s failed", row_id)
            await _fail(target, "Something went wrong while downloading.")


async def _run_sources(target: Target, index: int) -> None:
    if target.pasted:
        # Its video is picked: only YouTube, even when the source order leaves it out.
        result = await youtube.run(target)
        if isinstance(result, Downloaded):
            await _send(target, result)
        return
    order = await user_settings.source_order()
    reasons = []
    while index < len(order):
        result = await SOURCES[order[index]](target)
        if isinstance(result, Waiting):
            return
        if isinstance(result, Downloaded):
            await _send(target, result)
            return
        reasons.append(result.reason)
        index += 1
        await store.update_request(target.id, source_index=index)
    # Every source ran out. YouTube never does (it waits for a Pick), so it isn't in the order.
    if user_settings.YOUTUBE not in order:
        reasons.append("YouTube is turned off.")
    reason = " ".join(reasons)
    if await store.unverified_downloads(target.id):
        # The user decides: Let one through, or Discard them all (the last Discard fails it).
        await store.update_request(target.id, state=RAN_OUT, error=reason, current_attempt_id=None)
        if await store.unverified_downloads(target.id):
            return
    await _fail(target, reason)


async def _send(target: Target, downloaded: Downloaded) -> None:
    """Send the file to the importer. The arrival is recorded first, with the place the file is
    about to go: `record_arrival` only moves a request on once, so of two endings racing (a Let
    through, a cancel) only the first sends its file and the other deletes its own; and a stop
    before the move is finished by `_resume_sending` after the restart."""
    destination = delivery.import_destination(downloaded.path)
    if not await download_requests.record_arrival(target.download_request_id, destination):
        delivery.delete_download(downloaded.path)
        await check_cancelled(target)  # cancelled, or ended by the other way: Cancelled
        return  # the other ending is still finishing the request
    await asyncio.to_thread(delivery.move_to, downloaded.path, destination)
    await store.finish(target.id, SENT)


async def _resume_sending(target: Target) -> bool:
    """Whether the request's arrival was already recorded (the app stopped while sending its
    file): then the file is moved where the arrival says, if it isn't there yet, and the request
    ends sent."""
    async with db.async_session() as session:
        request = await session.get(DownloadRequest, target.download_request_id)
        sent = (download_requests.ARRIVED, download_requests.CLOSED)
        if request is None or request.status not in sent:
            return False
        destination = Path(request.import_path or "")
    attempt = await store.current_attempt(target.id, running=False)
    if attempt is not None and not destination.is_file():
        source = delivery.finished_file(delivery.attempt_folder(target.id, attempt.id))
        if source is not None:
            await asyncio.to_thread(delivery.move_to, source, destination)
    await store.finish(target.id, SENT)
    return True


async def _fail(target: Target, reason: str) -> None:
    if await store.finish(target.id, FAILED, reason):
        await download_requests.record_failure(target.download_request_id, reason)


async def _waiting_rows() -> list[DownloaderRequest]:
    """The unfinished requests, the ones that were running before a restart first."""
    async with db.async_session() as session:
        return list(
            await session.scalars(
                select(DownloaderRequest)
                .where(DownloaderRequest.state.not_in(FINISHED))
                .order_by(
                    case((DownloaderRequest.state == QUEUED, 1), else_=0), DownloaderRequest.id
                )
            )
        )


# The running supervisor, for the admit handler to wake.
_active: Supervisor | None = None


def wake() -> None:
    if _active is not None:
        _active.wake()


supervisor = Supervisor()
