"""Reading and writing the downloader's rows, each call in a session of its own (the supervisor's
steps run side by side and outlive any one request)."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import and_, delete, exists, false, func, insert, literal, or_, select, update
from sqlalchemy.orm import aliased

from bears.core import db
from bears.core.library.models import DownloadRequest
from bears.core.library.same_track import same_track
from bears.modules.downloader import clock, delivery
from bears.modules.downloader.models import (
    CANCELLED,
    DISCOVERY,
    FAILED,
    FINISHED,
    MISSING_TRACK,
    PASTED,
    QUEUED,
    REDOWNLOAD,
    WAITING_FOR_PICK,
    DownloaderAttempt,
    DownloaderRequest,
    UnverifiedDownload,
)


def now() -> datetime:
    """The clock's time as the tables keep it: naive UTC."""
    return clock.now().replace(tzinfo=None)


@dataclass(frozen=True)
class Target:
    """What a request asks for, as the steps read it."""

    id: int  # the downloader row
    download_request_id: int
    artist: str
    title: str
    album: str | None
    duration: float | None
    recording_id: str | None
    album_key: str | None
    # A pasted link: its video is the only thing to fetch, and its file is named after it.
    pasted: bool = False


def target(row: DownloaderRequest) -> Target:
    return Target(
        id=row.id,
        download_request_id=row.download_request_id,
        artist=row.artist,
        title=row.title,
        album=row.album,
        duration=row.duration,
        recording_id=row.recording_id,
        album_key=row.album_key,
        pasted=row.origin == PASTED,
    )


async def get(row_id: int) -> DownloaderRequest | None:
    async with db.async_session() as session:
        return await session.get(DownloaderRequest, row_id)


async def update_request(row_id: int, **values) -> bool:
    """Change an unfinished request; False when it has finished meanwhile (cancelled from the
    page, say), which then stays as it is."""
    async with db.async_session() as session:
        result = await session.execute(
            update(DownloaderRequest)
            .where(DownloaderRequest.id == row_id, DownloaderRequest.state.not_in(FINISHED))
            .values(updated_at=now(), **values)
        )
        await session.commit()
        return result.rowcount > 0


async def finish(row_id: int, state: str, error: str | None = None) -> bool:
    """End the request as `state` (sent, failed or cancelled), unless it already ended. Its
    leftover Unverified downloads are deleted, however it ended."""
    row = await get(row_id)
    if row is None or row.state in FINISHED:
        return False
    # Before (so the page never shows an ended request with any) and after (one a running step
    # added meanwhile).
    await _delete_leftovers(row_id)
    ended = await update_request(
        row_id, state=state, error=error, finished_at=now(), speed=None, current_attempt_id=None
    )
    await _delete_leftovers(row_id)
    return ended


async def _delete_leftovers(row_id: int) -> None:
    for unverified in await unverified_downloads(row_id):
        await delete_unverified(unverified)


async def add_unverified(
    row_id: int, attempt_id: int, outcome: str, outcome_kind: str, **values
) -> bool:
    """Keep an attempt's file as an Unverified download and store the attempt's `outcome` (and
    what it counts as, `outcome_kind`), in one go (a stop between the two would leave the
    attempt running, to be tried again after a restart, with a second row for the same file).
    One row per attempt. False when the request
    has ended meanwhile (Let through or Cancel while it was being checked): nothing is stored and
    the file is the caller's to delete. The row is only added while the request is unfinished,
    checked in the same statement, so an ending's clean-up (`finish`) never misses it."""
    columns = {
        "request_id": row_id,
        "attempt_id": attempt_id,
        "created_at": now(),
        **values,
    }
    table = UnverifiedDownload.__table__
    rows = select(*(literal(v, table.c[k].type).label(k) for k, v in columns.items())).where(
        exists().where(DownloaderRequest.id == row_id, DownloaderRequest.state.not_in(FINISHED)),
        ~exists().where(UnverifiedDownload.attempt_id == attempt_id),
    )
    async with db.async_session() as session:
        await session.execute(insert(UnverifiedDownload).from_select(list(columns), rows))
        kept = await session.scalar(
            select(UnverifiedDownload.id).where(UnverifiedDownload.attempt_id == attempt_id)
        )
        await session.execute(
            update(DownloaderAttempt)
            .where(DownloaderAttempt.id == attempt_id)
            .values(outcome=outcome, outcome_kind=outcome_kind)
        )
        await session.commit()
    return kept is not None


async def unverified_downloads(row_id: int) -> list[UnverifiedDownload]:
    async with db.async_session() as session:
        return list(
            await session.scalars(
                select(UnverifiedDownload)
                .where(UnverifiedDownload.request_id == row_id)
                .order_by(UnverifiedDownload.id)
            )
        )


async def get_unverified(row_id: int, unverified_id: int) -> UnverifiedDownload | None:
    async with db.async_session() as session:
        unverified = await session.get(UnverifiedDownload, unverified_id)
        return unverified if unverified is not None and unverified.request_id == row_id else None


async def delete_unverified(unverified: UnverifiedDownload, keep_file: bool = False) -> bool:
    """Forget an Unverified download and delete its file (unless `keep_file`: it was let
    through). False when it was already gone."""
    async with db.async_session() as session:
        result = await session.execute(
            delete(UnverifiedDownload).where(UnverifiedDownload.id == unverified.id)
        )
        await session.commit()
    if not keep_file:
        delivery.delete_download(Path(unverified.path))
    return result.rowcount > 0


async def add_attempt(row_id: int, **values) -> DownloaderAttempt:
    """A new attempt with its download folder, made the request's current attempt, in one go: a
    stop between them would leave an attempt with no outcome that a restart never picks up (it
    starts the next one beside it), or one without a folder."""
    async with db.async_session() as session:
        attempt = DownloaderAttempt(request_id=row_id, created_at=now(), **values)
        session.add(attempt)
        await session.flush()
        attempt.folder = delivery.attempt_folder(row_id, attempt.id).name
        await session.execute(
            update(DownloaderRequest)
            .where(DownloaderRequest.id == row_id, DownloaderRequest.state.not_in(FINISHED))
            .values(
                current_attempt_id=attempt.id,
                bytes_done=0,
                progress=None,
                speed=None,
                progressed_at=now(),
                updated_at=now(),
            )
        )
        await session.commit()
    return attempt


async def update_attempt(attempt_id: int, **values) -> None:
    async with db.async_session() as session:
        await session.execute(
            update(DownloaderAttempt).where(DownloaderAttempt.id == attempt_id).values(**values)
        )
        await session.commit()


async def drop_attempt(row_id: int, attempt_id: int) -> None:
    """Forget an attempt that said nothing about its file (slskd out of reach): it's no longer
    the request's current one, nor in "what was tried"."""
    async with db.async_session() as session:
        await session.execute(
            update(DownloaderRequest)
            .where(
                DownloaderRequest.id == row_id, DownloaderRequest.current_attempt_id == attempt_id
            )
            .values(current_attempt_id=None, updated_at=now())
        )
        await session.execute(delete(DownloaderAttempt).where(DownloaderAttempt.id == attempt_id))
        await session.commit()


async def watch_transfer(attempt_id: int, transfer_id: str) -> bool:
    """Store the slskd transfer id on the attempt unless another attempt stores it already;
    whether it was stored. One statement, so two attempts taking the same transfer at once can't
    both get it."""
    other = aliased(DownloaderAttempt)
    taken = exists().where(other.transfer_id == transfer_id, other.id != attempt_id)
    async with db.async_session() as session:
        result = await session.execute(
            update(DownloaderAttempt)
            .where(DownloaderAttempt.id == attempt_id, ~taken)
            .values(transfer_id=transfer_id)
            .execution_options(synchronize_session=False)
        )
        await session.commit()
    return result.rowcount > 0


async def attempts(row_id: int) -> list[DownloaderAttempt]:
    async with db.async_session() as session:
        return list(
            await session.scalars(
                select(DownloaderAttempt)
                .where(DownloaderAttempt.request_id == row_id)
                .order_by(DownloaderAttempt.id)
            )
        )


async def pick_attempt(row_id: int, **values) -> bool:
    """Queue a request waiting for a pick again, with the picked video as its current attempt,
    in one transaction; False (nothing stored) when it isn't waiting for a pick any more (picked
    or cancelled just now)."""
    async with db.async_session() as session:
        claimed = await session.execute(
            update(DownloaderRequest)
            .where(DownloaderRequest.id == row_id, DownloaderRequest.state == WAITING_FOR_PICK)
            .values(state=QUEUED, error=None, updated_at=now())
        )
        if claimed.rowcount == 0:
            await session.rollback()
            return False
        attempt = DownloaderAttempt(request_id=row_id, created_at=now(), **values)
        session.add(attempt)
        await session.flush()
        await session.execute(
            update(DownloaderRequest)
            .where(DownloaderRequest.id == row_id)
            .values(
                current_attempt_id=attempt.id,
                bytes_done=0,
                progress=None,
                speed=None,
                progressed_at=now(),
            )
        )
        await session.commit()
    return True


async def current_attempt(row_id: int, running: bool = True) -> DownloaderAttempt | None:
    """The attempt the request is on: while it hasn't ended (after a restart, say), or with
    `running=False` also once it has an outcome (a YouTube fetch that finished)."""
    async with db.async_session() as session:
        row = await session.get(DownloaderRequest, row_id)
        if row is None or row.current_attempt_id is None:
            return None
        attempt = await session.get(DownloaderAttempt, row.current_attempt_id)
        if attempt is None or (running and attempt.outcome is not None):
            return None
        return attempt


async def rows_for(download_request_ids: list[int]) -> dict[int, int]:
    """The downloader rows of these Download requests (the ones admitted), by request id."""
    async with db.async_session() as session:
        rows = await session.execute(
            select(DownloaderRequest.download_request_id, DownloaderRequest.id).where(
                DownloaderRequest.download_request_id.in_(download_request_ids)
            )
        )
        return {request_id: row_id for request_id, row_id in rows}


async def album_sources(target: Target) -> list[tuple[str, str]]:
    """(peer, file) of the Soulseek files other requests of the same album got, or are getting:
    the same album key, or for requests without one (Discovery) the same artist and album
    text."""
    if target.album_key is not None:
        same_album = DownloaderRequest.album_key == target.album_key
    elif target.album:
        same_album = (
            DownloaderRequest.album_key.is_(None)
            & (func.lower(DownloaderRequest.artist) == target.artist.lower())
            & (func.lower(DownloaderRequest.album) == target.album.lower())
        )
    else:
        return []
    async with db.async_session() as session:
        rows = await session.execute(
            select(DownloaderAttempt.peer, DownloaderAttempt.file)
            .join(DownloaderRequest, DownloaderRequest.id == DownloaderAttempt.request_id)
            .where(
                same_album,
                DownloaderRequest.id != target.id,
                DownloaderRequest.state.not_in((FAILED, CANCELLED)),
                DownloaderAttempt.source == "soulseek",
                DownloaderAttempt.outcome.is_(None),
                DownloaderAttempt.peer.is_not(None),
            )
        )
        return [(peer, file) for peer, file in rows]


def origin_of(request: DownloadRequest) -> str:
    """Where a core Download request came from: a Library track (Redownload), an album's
    Missing track, a pasted link, or Discovery."""
    if request.video_url is not None:
        return PASTED
    if request.track_id is not None:
        return REDOWNLOAD
    if request.album_key and request.release_track_id:
        return MISSING_TRACK
    return DISCOVERY


def _same_target(request: DownloadRequest):
    """The Download requests for the same target as `request`, in SQL (Discovery's are narrowed
    further by `same_track`)."""
    origin = origin_of(request)
    if origin == PASTED:
        return DownloadRequest.video_url == request.video_url
    if origin == REDOWNLOAD:
        return DownloadRequest.track_id == request.track_id
    if origin == MISSING_TRACK:
        return and_(
            DownloadRequest.album_key == request.album_key,
            DownloadRequest.release_track_id == request.release_track_id,
        )
    by_recording = (
        DownloadRequest.recording_id == request.recording_id if request.recording_id else false()
    )
    return and_(
        DownloadRequest.track_id.is_(None),
        DownloadRequest.release_track_id.is_(None),
        DownloadRequest.video_url.is_(None),
        or_(DownloadRequest.match_key == request.match_key, by_recording),
    )


async def _for_same_target(session, request: DownloadRequest, *where) -> list[DownloadRequest]:
    """The other Download requests for the same target as `request` (`where` narrows them): the
    same Library track, the same Missing track, the same pasted video, or for Discovery the same
    track by `same_track`."""
    found = list(
        await session.scalars(
            select(DownloadRequest).where(
                _same_target(request), DownloadRequest.id != request.id, *where
            )
        )
    )
    if origin_of(request) != DISCOVERY:
        return found
    return [
        r
        for r in found
        if same_track(
            request.recording_id, request.match_key or "", r.recording_id, r.match_key or ""
        )
    ]


async def tried_again(download_request_ids: list[int]) -> set[int]:
    """Which of these Download requests have been tried again: a newer request exists for the
    same target, made by Try again or by a Library or Discovery row's Retry."""
    if not download_request_ids:
        return set()
    async with db.async_session() as session:
        found = set()
        for request_id in download_request_ids:
            request = await session.get(DownloadRequest, request_id)
            if request is not None and await _for_same_target(
                session, request, DownloadRequest.id > request.id
            ):
                found.add(request_id)
        return found


async def tried_before(download_request_id: int, source: str) -> list[DownloaderAttempt]:
    """The `source` attempts of earlier requests for the same target as the Download request
    (Try again makes a new request)."""
    async with db.async_session() as session:
        request = await session.get(DownloadRequest, download_request_id)
        if request is None:
            return []
        earlier = await _for_same_target(session, request, DownloadRequest.id < request.id)
        if not earlier:
            return []
        return list(
            await session.scalars(
                select(DownloaderAttempt)
                .join(DownloaderRequest, DownloaderAttempt.request_id == DownloaderRequest.id)
                .where(
                    DownloaderRequest.download_request_id.in_([r.id for r in earlier]),
                    DownloaderAttempt.source == source,
                )
                .order_by(DownloaderAttempt.id)
            )
        )
