"""The downloader supervisor: runs the admitted requests, up to the Downloads at once setting at a
time (read each round, so a change applies as soon as a slot frees).

The job queue runs one job at a time per lane, so the `download.request` handler only admits a
request (`admit.py`) and this loop, started with the app, does the downloading. Each request
tries the Download sources in order (`SOURCES`, `source_order`), moving to the next when one
runs out, and ends sent (the file is in the import folder), failed or cancelled.

The state lives in the downloader's tables, so after a restart every unfinished request picks up
again, running ones first, each starting its current step over (a Soulseek transfer slskd still
has is picked up where it is). Stopping the supervisor leaves the running requests as they are
for that. Cancellation is checked between steps and on each progress poll
(`steps.check_cancelled`)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress

import httpx
from sqlalchemy import case, select

from bears.core import db
from bears.core.library import download_requests
from bears.modules.downloader import clock, delivery, soulseek, store, user_settings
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
from bears.modules.downloader.steps import Cancelled, Downloaded, SourceResult, check_cancelled
from bears.modules.downloader.store import Target

log = logging.getLogger(__name__)

# How often the loop looks for new or cancelled requests when nothing wakes it.
_IDLE_S = 2.0

# Each Download source's step: run the request on it until it has a file or runs out.
Source = Callable[[Target], Awaitable[SourceResult]]
SOURCES: dict[str, Source] = {soulseek.SOURCE: soulseek.run}


def source_order() -> list[str]:
    """The Download sources, in the order requests try them (ticket 07 makes it a setting)."""
    return [soulseek.SOURCE]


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
        at_once = await user_settings.downloads_at_once()
        waiting = await _waiting_rows()
        for row in waiting:
            if row.id in self._running:
                continue
            if await download_requests.is_cancelled(row.download_request_id):
                await store.finish(row.id, CANCELLED)
                continue
            if row.state in WAITING or len(self._running) >= at_once:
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
        # Finished meanwhile: the round's rows were read before a running one ended.
        if row is None or row.state in FINISHED or row.state in WAITING:
            return
        target = store.target(row)
        try:
            await check_cancelled(target)
            await _run_sources(target, row.source_index)
        except Cancelled:
            await store.finish(row_id, CANCELLED)
        except httpx.HTTPError as exc:
            log.warning("Download %s: slskd failed: %s", row_id, exc)
            await _fail(target, "Couldn't reach slskd.")
        except Exception:
            log.exception("Download %s failed", row_id)
            await _fail(target, "Something went wrong while downloading.")


async def _run_sources(target: Target, index: int) -> None:
    order = source_order()
    reasons = []
    while index < len(order):
        result = await SOURCES[order[index]](target)
        if isinstance(result, Downloaded):
            await _send(target, result)
            return
        reasons.append(result.reason)
        index += 1
        await store.update_request(target.id, source_index=index)
    reason = " ".join(reasons) or "Soulseek and YouTube are both turned off."
    if await store.unverified_downloads(target.id):
        # The user decides: Let one through, or Discard them all (the last Discard fails it).
        await store.update_request(target.id, state=RAN_OUT, error=reason, current_attempt_id=None)
        if await store.unverified_downloads(target.id):
            return
    await _fail(target, reason)


async def _send(target: Target, downloaded: Downloaded) -> None:
    try:
        await check_cancelled(target)
    except Cancelled:
        downloaded.path.unlink(missing_ok=True)
        delivery.remove_download_folder(downloaded.path)
        raise
    path = delivery.move_to_import_folder(downloaded.path)
    arrived = await download_requests.record_arrival(target.download_request_id, path)
    # Cancelled just now: the file stays in the import folder as an ordinary Incoming track.
    await store.finish(target.id, SENT if arrived else CANCELLED)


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
