"""The `download.request` job handler: it only admits the request, storing a downloader row in
state `queued` for the supervisor to run. Safe to run again: a request admitted once isn't
admitted twice."""

from sqlalchemy import select

from bears.core import db
from bears.core.jobs import JobQueue
from bears.core.library.download_requests import CANCELLED, DOWNLOAD_JOB
from bears.core.library.models import DownloadRequest
from bears.modules.downloader import supervisor
from bears.modules.downloader.models import (
    DISCOVERY,
    MISSING_TRACK,
    QUEUED,
    REDOWNLOAD,
    DownloaderRequest,
)
from bears.modules.downloader.store import now


def _origin(request: DownloadRequest) -> str:
    if request.track_id is not None:
        return REDOWNLOAD
    if request.album_key and request.release_track_id:
        return MISSING_TRACK
    return DISCOVERY


async def admit(payload: dict) -> None:
    """Store the request (its search text from the job's payload) as queued."""
    request_id = payload["request_id"]
    async with db.async_session() as session:
        admitted = await session.scalar(
            select(DownloaderRequest.id).where(DownloaderRequest.download_request_id == request_id)
        )
        request = await session.get(DownloadRequest, request_id)
        if admitted is not None or request is None or request.status == CANCELLED:
            return
        duration = payload.get("duration")
        session.add(
            DownloaderRequest(
                download_request_id=request_id,
                artist=payload.get("artist") or "",
                title=payload.get("title") or "",
                album=payload.get("album"),
                duration=float(duration) if duration is not None else None,
                recording_id=payload.get("recording_id"),
                origin=_origin(request),
                album_key=request.album_key,
                state=QUEUED,
                source_index=0,
                created_at=now(),
                updated_at=now(),
            )
        )
        await session.commit()
    supervisor.wake()


def register_download_job(queue: JobQueue) -> None:
    """Fulfil Download requests: with this registered, the Library and Discovery offer them."""
    queue.register(DOWNLOAD_JOB, admit)
