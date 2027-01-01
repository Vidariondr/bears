"""Download requests: asking for one track to be downloaded, a Redownload of a Library track, a
Missing track of a linked album, a Playlist track from Discovery or a YouTube video pasted on the
Downloader page (GLOSSARY.md). Kept in `bears.core` because four modules share them without
calling each other: the Library and Discovery create them, the downloader fulfils them (and makes
the pasted ones) and the importer reviews what arrives.

Creating a request enqueues a `download.request` job whose payload is the search text: `artist`,
`title`, `album`, `duration` (seconds or null) and `request_id`, plus `recording_id` (the
recording MBID or null) for a Discovery request, or `video_url` (the watch URL, already picked)
for a pasted one. The downloader registers the
handler for it and reports back with `record_arrival` (the file is in the import folder) or
`record_failure`, checking `is_cancelled` as it goes; meanwhile it may set the request Waiting
for a pick (`record_waiting`) and back (`record_resumed`); a job that fails marks its request failed
too. The importer finds a request by the arrived file's path (`request_for_import_path`) and
ends it with `close_request` on Accept or Reject.

A request is cancelled when its target goes first: the Library track is removed, or the Missing
track stops being missing (filled by another Accept, the album relinked or unlinked, the album
gone). A job not yet arrived is then asked to stop.

Functions taking a session use the caller's (the scan, the Library's requests); the ones the
downloader and importer call open their own."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.db import async_session
from bears.core.jobs import JobQueue
from bears.core.library.matching import ReleaseTrack, match_tracks
from bears.core.library.models import DownloadRequest, LibraryAlbum, LibraryTrack
from bears.core.library.releases import cached_tracklist
from bears.core.library.same_track import match_key, same_track
from bears.core.models import Job

DOWNLOAD_JOB = "download.request"

REQUESTED, WAITING, ARRIVED, FAILED, CLOSED, CANCELLED = (
    "requested",
    "waiting",  # Waiting for a pick: the downloader waits for the user (GLOSSARY.md)
    "arrived",
    "failed",
    "closed",
    "cancelled",
)
OPEN = (REQUESTED, WAITING, ARRIVED)  # still on its way to the Library
SHOWN = (REQUESTED, WAITING, ARRIVED, FAILED)  # a state the track's row shows
NOT_ARRIVED = (REQUESTED, WAITING)  # on its way, the file not yet in the import folder

# The queue the download jobs run on, for asking a running one to stop.
_queue: JobQueue | None = None


def register_download_requests(queue: JobQueue) -> None:
    """Watch `queue` for failed download jobs (each marks its request failed). The downloader
    registers the `DOWNLOAD_JOB` handler itself."""
    global _queue
    _queue = queue
    queue.on_failure(DOWNLOAD_JOB, _job_failed)


def downloads_available(queue: JobQueue) -> bool:
    """Whether anything fulfils Download requests: a `DOWNLOAD_JOB` handler is registered."""
    return queue.has_handler(DOWNLOAD_JOB)


async def _job_failed(payload: dict, error: str) -> None:
    request_id = payload.get("request_id")
    if isinstance(request_id, int):
        await record_failure(request_id, error)


def _now() -> datetime:
    return datetime.now(UTC)


# --- Creating ---------------------------------------------------------------------------------


class NotRequestable(LookupError):
    """The track to request is gone, or the Missing track isn't missing (any more)."""


async def _create(
    session: AsyncSession,
    queue: JobQueue,
    search: dict,
    *,
    track_id: int | None = None,
    album_key: str | None = None,
    release_track_id: str | None = None,
    recording_id: str | None = None,
    match_key: str | None = None,
    video_url: str | None = None,
) -> DownloadRequest:
    now = _now()
    request = DownloadRequest(
        track_id=track_id,
        album_key=album_key,
        release_track_id=release_track_id,
        recording_id=recording_id,
        match_key=match_key,
        video_url=video_url,
        status=REQUESTED,
        created_at=now,
        updated_at=now,
    )
    session.add(request)
    await session.commit()  # the queue writes the job with its own session
    request.job_id = await queue.enqueue(DOWNLOAD_JOB, {**search, "request_id": request.id})
    await session.commit()
    return request


async def request_redownload(
    session: AsyncSession, queue: JobQueue, track_id: int
) -> DownloadRequest:
    """A Redownload of the Library track, or its request already on the way. Raises
    `NotRequestable` when the track is gone."""
    track = await session.get(LibraryTrack, track_id)
    if track is None:
        raise NotRequestable(track_id)
    existing = await session.scalar(_latest(DownloadRequest.track_id == track_id))
    if existing is not None and existing.status in OPEN:
        return existing
    search = {
        "artist": track.artist or track.album_artist,
        "title": track.title,
        "album": track.album,
        "duration": track.length,
    }
    return await _create(session, queue, search, track_id=track_id)


async def missing_tracks(session: AsyncSession, album_key: str) -> list[ReleaseTrack]:
    """The album's Missing tracks against its cached tracklist (none while nothing is cached)."""
    tracklist = await cached_tracklist(session, album_key)
    if tracklist is None:
        return []
    tracks = list(
        await session.scalars(select(LibraryTrack).where(LibraryTrack.album_key == album_key))
    )
    return match_tracks(tracks, tracklist.tracks).missing


async def request_missing(
    session: AsyncSession, queue: JobQueue, album_key: str, release_track_ids: list[str]
) -> list[DownloadRequest]:
    """One request per Missing track of the album named (each already on its way is returned as
    it is). Raises `NotRequestable` when one of them isn't a Missing track of the album."""
    album = await session.scalar(select(LibraryAlbum).where(LibraryAlbum.key == album_key))
    missing = {t.release_track_id: t for t in await missing_tracks(session, album_key)}
    if album is None or any(rid not in missing for rid in release_track_ids):
        raise NotRequestable(album_key)
    requests = []
    for release_track_id in release_track_ids:
        existing = await session.scalar(
            _latest(
                DownloadRequest.album_key == album_key,
                DownloadRequest.release_track_id == release_track_id,
            )
        )
        if existing is not None and existing.status in OPEN:
            requests.append(existing)
            continue
        release_track = missing[release_track_id]
        search = {
            "artist": release_track.artist or album.album_artist,
            "title": release_track.title,
            "album": album.album,
            "duration": release_track.length,
        }
        requests.append(
            await _create(
                session,
                queue,
                search,
                album_key=album_key,
                release_track_id=release_track_id,
            )
        )
    return requests


def _discovery_match(recording_id: str | None, key: str):
    """The requests for a Playlist track, by `same_track` in SQL: the same recording MBID, or the
    same key when one side has no MBID."""
    if recording_id:
        return or_(
            DownloadRequest.recording_id == recording_id,
            and_(DownloadRequest.match_key == key, DownloadRequest.recording_id.is_(None)),
        )
    return DownloadRequest.match_key == key


async def request_discovery(
    session: AsyncSession,
    queue: JobQueue,
    *,
    artist: str,
    title: str,
    album: str | None,
    duration: float | None,
    recording_id: str | None,
) -> DownloadRequest:
    """A Download request for a Playlist track from Discovery, or the request already on its way
    for the same track (`same_track`). It has no Library target: what arrives is an ordinary
    Incoming track."""
    key = match_key(artist, title)
    existing = await session.scalar(_latest(_discovery_match(recording_id, key)))
    if existing is not None and existing.status in OPEN:
        return existing
    search = {
        "artist": artist,
        "title": title,
        "album": album,
        "duration": duration,
        "recording_id": recording_id,
    }
    return await _create(session, queue, search, recording_id=recording_id, match_key=key)


async def request_pasted(
    session: AsyncSession,
    queue: JobQueue,
    *,
    artist: str,
    title: str,
    duration: float | None,
    video_url: str,
) -> DownloadRequest:
    """A Download request for a YouTube video the user pasted on the Downloader page (its watch
    URL), or the one already on its way for the same video. It has no Library target, and the
    downloader fetches the video straight away: the job's payload carries `video_url`."""
    existing = await session.scalar(_latest(DownloadRequest.video_url == video_url))
    if existing is not None and existing.status in NOT_ARRIVED:
        return existing
    search = {
        "artist": artist,
        "title": title,
        "album": None,
        "duration": duration,
        "video_url": video_url,
    }
    return await _create(session, queue, search, video_url=video_url)


async def queued_payload(session: AsyncSession, request: DownloadRequest) -> dict | None:
    """The payload of the `download.request` job the request was queued with (None while it
    isn't queued yet): what the downloader admits it from, for one that admits it early."""
    if request.job_id is None:
        return None
    payload = await session.scalar(select(Job.payload).where(Job.id == request.job_id))
    return json.loads(payload) if payload else None


async def pasted_on_its_way(session: AsyncSession, video_urls: list[str]) -> dict[str, int]:
    """The pasted videos among `video_urls` (watch URLs) that are on their way (not yet arrived,
    failed or cancelled), with their request's id."""
    rows = await session.execute(
        select(DownloadRequest.video_url, DownloadRequest.id).where(
            DownloadRequest.video_url.in_(video_urls), DownloadRequest.status.in_(NOT_ARRIVED)
        )
    )
    return {url: request_id for url, request_id in rows}


# --- What the Library shows -------------------------------------------------------------------


@dataclass(frozen=True)
class RequestState:
    id: int
    status: str  # "requested" | "waiting" | "arrived" | "failed"
    error: str | None


def _latest(*where):
    return select(DownloadRequest).where(*where).order_by(DownloadRequest.id.desc()).limit(1)


def _states(rows, key) -> dict:
    """The latest request per target, when its state is one a row shows."""
    latest: dict = {}
    for row in sorted(rows, key=lambda r: r.id):
        latest[key(row)] = row
    return {
        k: RequestState(id=r.id, status=r.status, error=r.error)
        for k, r in latest.items()
        if r.status in SHOWN
    }


async def track_request_states(
    session: AsyncSession, track_ids: list[int]
) -> dict[int, RequestState]:
    rows = await session.scalars(
        select(DownloadRequest).where(DownloadRequest.track_id.in_(track_ids))
    )
    return _states(rows, lambda r: r.track_id)


async def missing_request_states(session: AsyncSession, album_key: str) -> dict[str, RequestState]:
    """By release track id."""
    rows = await session.scalars(
        select(DownloadRequest).where(DownloadRequest.album_key == album_key)
    )
    return _states(rows, lambda r: r.release_track_id)


async def discovery_request_states(
    session: AsyncSession, tracks: list[tuple[str | None, str | None, str | None]]
) -> list[RequestState | None]:
    """The latest request's state for each Playlist track (`(recording_id, artist, title)`), by
    `same_track`, in the same order; None when it has none to show."""
    keys = [(mbid, match_key(artist, title)) for mbid, artist, title in tracks]
    rows = list(
        await session.scalars(
            select(DownloadRequest).where(
                or_(
                    DownloadRequest.recording_id.in_({mbid for mbid, _ in keys if mbid}),
                    DownloadRequest.match_key.in_({key for _, key in keys}),
                )
            )
        )
    )
    states: list[RequestState | None] = []
    for mbid, key in keys:
        mine = [r for r in rows if same_track(mbid, key, r.recording_id, r.match_key or "")]
        latest = max(mine, key=lambda r: r.id, default=None)
        shown = latest is not None and latest.status in SHOWN
        states.append(RequestState(latest.id, latest.status, latest.error) if shown else None)
    return states


# --- Keeping requests in step with the Library ------------------------------------------------


async def _cancel(session: AsyncSession, requests) -> None:
    for request in requests:
        if request.status == REQUESTED and request.job_id:
            await session.execute(
                update(Job)
                .where(Job.id == request.job_id, Job.status == "queued")
                .values(status="cancelled", updated_at=_now())
            )
            if _queue is not None:
                _queue.cancel(request.job_id)
        request.status = CANCELLED
        request.updated_at = _now()


async def cancel_for_track(session: AsyncSession, track_id: int) -> None:
    """The Library track is gone: its open request is cancelled."""
    await _cancel(
        session,
        await session.scalars(
            select(DownloadRequest).where(
                DownloadRequest.track_id == track_id, DownloadRequest.status.in_(OPEN)
            )
        ),
    )


async def settle_missing(session: AsyncSession, album_key: str, missing: set[str]) -> None:
    """The album's Missing tracks are now `missing` (release track ids; empty when it has no
    cached tracklist or is gone): an open request for any other is cancelled."""
    await _cancel(
        session,
        await session.scalars(
            select(DownloadRequest).where(
                DownloadRequest.album_key == album_key,
                DownloadRequest.status.in_(OPEN),
                DownloadRequest.release_track_id.not_in(missing),
            )
        ),
    )


async def move_album(session: AsyncSession, old_key: str, new_key: str) -> None:
    """The album (and its hand link) is now known by `new_key`: its requests follow."""
    await session.execute(
        update(DownloadRequest)
        .where(DownloadRequest.album_key == old_key)
        .values(album_key=new_key)
    )


# --- For the downloader and the importer ------------------------------------------------------


async def _set(request_id: int, from_states: tuple[str, ...], **values) -> bool:
    async with async_session() as session:
        result = await session.execute(
            update(DownloadRequest)
            .where(DownloadRequest.id == request_id, DownloadRequest.status.in_(from_states))
            .values(updated_at=_now(), **values)
        )
        await session.commit()
        return result.rowcount > 0


async def record_arrival(request_id: int, import_path: Path | str) -> bool:
    """The downloader put the requested file at `import_path` (in the import folder). False when
    the request was cancelled meanwhile: the file is then an ordinary Incoming track."""
    return await _set(request_id, NOT_ARRIVED, status=ARRIVED, import_path=str(import_path))


async def record_failure(request_id: int, error: str) -> None:
    """The download couldn't be done; the Library shows "Download failed" with Retry."""
    await _set(request_id, NOT_ARRIVED, status=FAILED, error=error)


async def record_waiting(request_id: int) -> None:
    """The downloader waits for the user to Pick (rows show "Waiting for a pick")."""
    await _set(request_id, (REQUESTED,), status=WAITING)


async def record_resumed(request_id: int) -> None:
    """The user picked: the request is on its way again."""
    await _set(request_id, (WAITING,), status=REQUESTED)


async def cancel_request(request_id: int) -> None:
    """The user cancelled the download (on the Downloader page): a request not yet arrived is
    cancelled, so its Library or Discovery row offers a new request again."""
    await _set(request_id, NOT_ARRIVED, status=CANCELLED)


async def is_cancelled(request_id: int) -> bool:
    """Whether the downloader should stop: the request was cancelled (or is unknown)."""
    async with async_session() as session:
        request = await session.get(DownloadRequest, request_id)
        return request is None or request.status == CANCELLED


async def request_for_import_path(
    path: Path | str, session: AsyncSession | None = None
) -> DownloadRequest | None:
    """The arrived request whose file is at `path`, if any (read with `session` when given)."""
    query = _latest(DownloadRequest.import_path == str(path), DownloadRequest.status == ARRIVED)
    if session is not None:
        return await session.scalar(query)
    async with async_session() as own:
        return await own.scalar(query)


async def arrived_request(session: AsyncSession, request_id: int) -> DownloadRequest | None:
    """The request, while its file is in the import folder awaiting review (it may have been
    cancelled since it arrived: its target went first)."""
    request = await session.get(DownloadRequest, request_id)
    return request if request is not None and request.status == ARRIVED else None


async def close_request(request_id: int) -> None:
    """The importer is done with the arrived file (Accept or Reject)."""
    await _set(request_id, (REQUESTED, ARRIVED), status=CLOSED)
