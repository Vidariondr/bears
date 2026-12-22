"""What the Downloader page shows, and what it can do to a request."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import or_, select

from bears.core import db
from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.core.library.models import DownloadRequest
from bears.modules.downloader import store, supervisor, youtube
from bears.modules.downloader.models import (
    CANCELLED,
    FAILED,
    FINISHED,
    QUEUED,
    RUNNING,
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


def _view(
    row: DownloaderRequest,
    attempt: DownloaderAttempt | None,
    tried: list[DownloaderAttempt],
    order: list[str],
) -> RequestView:
    return RequestView(
        id=row.id,
        artist=row.artist,
        title=row.title,
        album=row.album,
        duration=row.duration,
        origin=row.origin,
        state=row.state,
        source=order[row.source_index] if row.source_index < len(order) else None,
        attempt=CurrentAttempt(attempt.peer, _file_name(attempt.file), attempt.quality)
        if attempt is not None
        else None,
        attempts=[
            TriedFile(a.source, a.peer, _file_name(a.file), a.quality, a.outcome) for a in tried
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
    Queued (oldest first) and Finished in the last 7 days (newest first)."""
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
        with_unverified = set(
            await session.scalars(
                select(UnverifiedDownload.request_id)
                .where(UnverifiedDownload.request_id.in_([r.id for r in rows]))
                .distinct()
            )
        )
    order = await source_order()
    result = Sections([], [], [], [])
    for row in rows:
        view = _view(row, attempts.get(row.current_attempt_id or 0), tried.get(row.id, []), order)
        if row.state in FINISHED:
            result.finished.append(view)
        elif row.state == WAITING_FOR_PICK or row.id in with_unverified:
            result.needs_you.append(view)
        elif row.state in RUNNING:
            result.active.append(view)
        elif row.state == QUEUED:
            result.queued.append(view)
    result.finished.sort(key=lambda v: v.finished_at or v.created_at, reverse=True)
    return result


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


async def try_again(row_id: int, queue: JobQueue) -> None:
    """A new Download request for a failed request's track, the way its Library or Discovery row
    asks for one (the request already on its way when there is one). The downloader then skips
    the Soulseek files this one tried. Raises `download_requests.NotRequestable` when the
    Library track or Missing track is gone."""
    row = await store.get(row_id)
    if row is None:
        raise NotFound(row_id)
    if row.state != FAILED:
        raise NotFailed(row_id)
    async with db.async_session() as session:
        request = await session.get(DownloadRequest, row.download_request_id)
        if request is None:
            raise NotFound(row_id)
        if request.track_id is not None:
            await download_requests.request_redownload(session, queue, request.track_id)
        elif request.album_key and request.release_track_id:
            await download_requests.request_missing(
                session, queue, request.album_key, [request.release_track_id]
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
