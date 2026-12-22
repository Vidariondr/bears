"""Reading and writing the downloader's rows, each call in a session of its own (the supervisor's
steps run side by side and outlive any one request)."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update

from bears.core import db
from bears.modules.downloader import clock
from bears.modules.downloader.models import (
    CANCELLED,
    FAILED,
    FINISHED,
    DownloaderAttempt,
    DownloaderRequest,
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
    """End the request as `state` (sent, failed or cancelled), unless it already ended."""
    return await update_request(
        row_id, state=state, error=error, finished_at=now(), speed=None, current_attempt_id=None
    )


async def add_attempt(row_id: int, **values) -> DownloaderAttempt:
    async with db.async_session() as session:
        attempt = DownloaderAttempt(request_id=row_id, created_at=now(), **values)
        session.add(attempt)
        await session.commit()
    await update_request(
        row_id,
        current_attempt_id=attempt.id,
        bytes_done=0,
        progress=None,
        speed=None,
        progressed_at=now(),
    )
    return attempt


async def update_attempt(attempt_id: int, **values) -> None:
    async with db.async_session() as session:
        await session.execute(
            update(DownloaderAttempt).where(DownloaderAttempt.id == attempt_id).values(**values)
        )
        await session.commit()


async def attempts(row_id: int) -> list[DownloaderAttempt]:
    async with db.async_session() as session:
        return list(
            await session.scalars(
                select(DownloaderAttempt)
                .where(DownloaderAttempt.request_id == row_id)
                .order_by(DownloaderAttempt.id)
            )
        )


async def current_attempt(row_id: int) -> DownloaderAttempt | None:
    """The attempt the request was on, while it hasn't ended (after a restart, say)."""
    async with db.async_session() as session:
        row = await session.get(DownloaderRequest, row_id)
        if row is None or row.current_attempt_id is None:
            return None
        attempt = await session.get(DownloaderAttempt, row.current_attempt_id)
        return attempt if attempt is not None and attempt.outcome is None else None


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
