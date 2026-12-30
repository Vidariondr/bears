"""What the Downloader page shows, and what it can do to a request."""

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import or_, select

from bears.config import settings
from bears.core import db
from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.core.library.models import DownloadRequest
from bears.modules.downloader import delivery, store, supervisor, youtube
from bears.modules.downloader.models import (
    CANCELLED,
    FAILED,
    FINISHED,
    MISSING_TRACK,
    PASTED,
    QUEUED,
    RAN_OUT,
    REDOWNLOAD,
    RUNNING,
    SENT,
    WAITING_FOR_PICK,
    DownloaderAttempt,
    DownloaderRequest,
    UnverifiedDownload,
)
from bears.modules.downloader.user_settings import source_order

# Finished requests show this long.
SHOWN_FOR = timedelta(days=7)


@dataclass(frozen=True)
class CurrentAttempt:
    peer: str | None
    file: str  # the file name, without the peer's folders
    quality: str | None


@dataclass(frozen=True)
class TriedFile:
    """One attempt, for "What was tried"."""

    source: str  # "soulseek" | "youtube"
    peer: str | None
    file: str  # the file name, without the peer's folders
    quality: str | None
    outcome: str | None  # None while it runs


@dataclass(frozen=True)
class UnverifiedView:
    """A downloaded file Verification didn't confirm, for Let through or Discard."""

    id: int
    file: str
    quality: str | None
    peer: str | None
    reason: str  # "another-recording" | "unknown"
    heard_as: str | None  # "Artist – Title", for another recording


@dataclass(frozen=True)
class RequestView:
    id: int
    artist: str
    title: str
    album: str | None
    duration: float | None
    origin: str
    state: str
    # The Download source it's on ("soulseek" or "youtube"); None once past the last.
    source: str | None
    attempt: CurrentAttempt | None
    attempts: list[TriedFile]  # oldest first
    unverified: list[UnverifiedView]  # oldest first
    progress: float | None  # 0..1
    speed: float | None  # bytes/second
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    # The YouTube videos offered, once it reached YouTube (`youtube_port.YouTubeOption`s).
    youtube_options: list[dict] | None


@dataclass(frozen=True)
class Sections:
    needs_you: list[RequestView]
    active: list[RequestView]
    queued: list[RequestView]
    finished: list[RequestView]


def _file_name(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]


def _shown_file(attempt: DownloaderAttempt, titles: dict[str, str]) -> str:
    """What an attempt's file is called on the page: a Soulseek file's name; a YouTube video's
    title when it was one of the options (`titles`, by watch URL), else its pasted link."""
    if attempt.source == youtube.SOURCE:
        return titles.get(attempt.file, attempt.file)
    return _file_name(attempt.file)


def _source(row: DownloaderRequest, order: list[str]) -> str | None:
    if row.origin == PASTED:
        return youtube.SOURCE  # whatever the order: its video is picked
    return order[row.source_index] if row.source_index < len(order) else None


def _view(
    row: DownloaderRequest,
    attempt: DownloaderAttempt | None,
    tried: list[DownloaderAttempt],
    unverified: list[UnverifiedDownload],
    order: list[str],
) -> RequestView:
    titles = {o["url"]: o["title"] for o in row.youtube_options or []}
    return RequestView(
        id=row.id,
        artist=row.artist,
        title=row.title,
        album=row.album,
        duration=row.duration,
        origin=row.origin,
        state=row.state,
        source=_source(row, order),
        attempt=CurrentAttempt(attempt.peer, _shown_file(attempt, titles), attempt.quality)
        if attempt is not None
        else None,
        attempts=[
            TriedFile(a.source, a.peer, _shown_file(a, titles), a.quality, a.outcome) for a in tried
        ],
        unverified=[
            UnverifiedView(u.id, u.file_name, u.quality, u.peer, u.reason, u.heard_as)
            for u in unverified
        ],
        progress=row.progress,
        speed=row.speed,
        error=row.error,
        created_at=row.created_at,
        finished_at=row.finished_at,
        youtube_options=row.youtube_options,
    )


async def sections() -> Sections:
    """The page's sections: Needs you (waiting for a pick, or with Unverified downloads), Active,
    Queued (oldest first) and Finished in the last 7 days (newest first; a failed request tried
    again isn't listed)."""
    async with db.async_session() as session:
        rows = list(
            await session.scalars(
                select(DownloaderRequest)
                .where(
                    or_(
                        DownloaderRequest.state.not_in(FINISHED),
                        DownloaderRequest.finished_at >= store.now() - SHOWN_FOR,
                    )
                )
                .order_by(DownloaderRequest.id)
            )
        )
        attempts: dict[int, DownloaderAttempt] = {}
        tried: dict[int, list[DownloaderAttempt]] = {}
        for a in await session.scalars(
            select(DownloaderAttempt)
            .where(DownloaderAttempt.request_id.in_([r.id for r in rows]))
            .order_by(DownloaderAttempt.id)
        ):
            attempts[a.id] = a
            tried.setdefault(a.request_id, []).append(a)
        unverified: dict[int, list[UnverifiedDownload]] = {}
        for u in await session.scalars(
            select(UnverifiedDownload)
            .where(UnverifiedDownload.request_id.in_([r.id for r in rows]))
            .order_by(UnverifiedDownload.id)
        ):
            unverified.setdefault(u.request_id, []).append(u)
    order = await source_order()
    # A failed request that's been tried again is history: the newer request shows instead.
    tried_again = await store.tried_again(
        [r.download_request_id for r in rows if r.state == FAILED]
    )
    result = Sections([], [], [], [])
    for row in rows:
        if row.state == FAILED and row.download_request_id in tried_again:
            continue
        view = _view(
            row,
            attempts.get(row.current_attempt_id or 0),
            tried.get(row.id, []),
            unverified.get(row.id, []),
            order,
        )
        if row.state in FINISHED:
            result.finished.append(view)
        elif _needs_you(row, row.id in unverified):
            result.needs_you.append(view)
        elif row.state in RUNNING:
            result.active.append(view)
        elif row.state == QUEUED:
            result.queued.append(view)
    result.finished.sort(key=lambda v: v.finished_at or v.created_at, reverse=True)
    return result


def _needs_you(row: DownloaderRequest, has_unverified: bool) -> bool:
    return row.state not in FINISHED and (
        row.state in (WAITING_FOR_PICK, RAN_OUT) or has_unverified
    )


async def needs_you_count() -> int:
    """How many requests wait for the user (the nav badge): Waiting for a pick, or with
    Unverified downloads."""
    async with db.async_session() as session:
        with_unverified = select(UnverifiedDownload.request_id)
        return len(
            list(
                await session.scalars(
                    select(DownloaderRequest.id).where(
                        DownloaderRequest.state.not_in(FINISHED),
                        or_(
                            DownloaderRequest.state.in_((WAITING_FOR_PICK, RAN_OUT)),
                            DownloaderRequest.id.in_(with_unverified),
                        ),
                    )
                )
            )
        )


class NotFound(LookupError):
    pass


class AlreadyFinished(Exception):
    pass


async def cancel(row_id: int) -> None:
    """Cancel a queued, running or waiting request: its core request is cancelled too (the
    Library or Discovery row offers it again), and a running one stops its transfer."""
    row = await store.get(row_id)
    if row is None:
        raise NotFound(row_id)
    if row.state in FINISHED:
        raise AlreadyFinished(row_id)
    await download_requests.cancel_request(row.download_request_id)
    await store.finish(row_id, CANCELLED)
    supervisor.wake()


async def pick(row_id: int, *, option_id: str | None = None, url: str | None = None) -> None:
    """Pick one of a waiting request's YouTube videos, or a pasted link (`youtube.pick`)."""
    row = await store.get(row_id)
    if row is None:
        raise NotFound(row_id)
    await youtube.pick(row_id, option_id=option_id, url=url)
    supervisor.wake()


class NotFailed(Exception):
    pass


class AlreadyTriedAgain(Exception):
    pass


async def try_again(row_id: int, queue: JobQueue) -> None:
    """A new Download request for a failed request's track, the way its Library or Discovery row
    asks for one, or for a pasted link the same video again (the request already on its way when
    there is one). The downloader then skips
    the Soulseek files this one tried. Raises `AlreadyTriedAgain` when a newer request for the
    track exists, and `download_requests.NotRequestable` when the Library track or Missing
    track is gone."""
    row = await store.get(row_id)
    if row is None:
        raise NotFound(row_id)
    if row.state != FAILED:
        raise NotFailed(row_id)
    if await store.tried_again([row.download_request_id]):
        raise AlreadyTriedAgain(row_id)
    # The failure reaches the core request in a write after the row's own (`supervisor._fail`):
    # a Try again in between would otherwise find that request still on its way and get it back.
    await download_requests.record_failure(row.download_request_id, row.error or "")
    async with db.async_session() as session:
        request = await session.get(DownloadRequest, row.download_request_id)
        if request is None:
            raise NotFound(row_id)
        if row.origin == REDOWNLOAD:
            await download_requests.request_redownload(session, queue, request.track_id)
        elif row.origin == MISSING_TRACK:
            await download_requests.request_missing(
                session, queue, request.album_key, [request.release_track_id]
            )
        elif row.origin == PASTED and request.video_url:
            await download_requests.request_pasted(
                session,
                queue,
                artist=row.artist,
                title=row.title,
                duration=row.duration,
                video_url=request.video_url,
            )
        else:
            await download_requests.request_discovery(
                session,
                queue,
                artist=row.artist,
                title=row.title,
                album=row.album,
                duration=row.duration,
                recording_id=row.recording_id,
            )


class FileGone(Exception):
    pass


async def _unfinished_with(row_id: int, unverified_id: int):
    row = await store.get(row_id)
    if row is None:
        raise NotFound(row_id)
    if row.state in FINISHED:
        raise AlreadyFinished(row_id)
    unverified = await store.get_unverified(row_id, unverified_id)
    if unverified is None:
        raise NotFound(unverified_id)
    return row, unverified


async def unverified_file(row_id: int, unverified_id: int) -> Path:
    """An Unverified download's file, to listen to. The path comes only from the row, and must
    still be a file inside the downloads folder."""
    unverified = await store.get_unverified(row_id, unverified_id)
    if unverified is None:
        raise NotFound(unverified_id)
    path = Path(unverified.path).resolve()
    if not path.is_relative_to(settings.downloads_dir.resolve()) or not path.is_file():
        raise FileGone(unverified_id)
    return path


async def let_through(row_id: int, unverified_id: int) -> None:
    """Send an Unverified download to the importer: the request ends (its running try stops,
    its other Unverified downloads are deleted)."""
    row, unverified = await _unfinished_with(row_id, unverified_id)
    path = Path(unverified.path)
    if not path.is_file():
        await store.delete_unverified(unverified)
        raise FileGone(unverified_id)
    if not await store.delete_unverified(unverified, keep_file=True):
        raise NotFound(unverified_id)  # let through or discarded just now
    # The arrival first, as the supervisor's `_send` does: of two endings racing (the request's
    # own confirmed file, a cancel) only the first moves its file into the import folder.
    destination = delivery.import_destination(path)
    if not await download_requests.record_arrival(row.download_request_id, destination):
        delivery.delete_download(path)
        if await download_requests.is_cancelled(row.download_request_id):
            await store.finish(row_id, CANCELLED)
        raise AlreadyFinished(row_id)
    await asyncio.to_thread(delivery.move_to, path, destination)
    await store.finish(row_id, SENT)
    supervisor.wake()


async def discard(row_id: int, unverified_id: int) -> None:
    """Delete an Unverified download. Discarding the last one of a request that has nothing more
    to try fails it."""
    row, unverified = await _unfinished_with(row_id, unverified_id)
    await store.delete_unverified(unverified)
    if row.state == RAN_OUT and not await store.unverified_downloads(row_id):
        reason = row.error or "Nothing more to try."
        if await store.finish(row_id, FAILED, reason):
            await download_requests.record_failure(row.download_request_id, reason)
