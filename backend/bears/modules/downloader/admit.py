"""The `download.request` job handler: it only admits the request, storing a downloader row in
state `queued` for the supervisor to run. A pasted link's request (`video_url` in the payload)
is admitted with its video already picked, the way a Pick stores one (`store.pick_attempt`), so
the supervisor goes straight to the fetch; the paste admits it itself before it returns
(`pasted`), and its job then finds it admitted. Safe to run again, and at the same time as
another admission of the same request: a request admitted once isn't admitted twice."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from bears.core import db
from bears.core.jobs import JobQueue
from bears.core.library.download_requests import CANCELLED, DOWNLOAD_JOB
from bears.core.library.models import DownloadRequest
from bears.modules.downloader import supervisor, youtube
from bears.modules.downloader.models import QUEUED, DownloaderAttempt, DownloaderRequest
from bears.modules.downloader.store import now, origin_of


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
        row = DownloaderRequest(
            download_request_id=request_id,
            artist=payload.get("artist") or "",
            title=payload.get("title") or "",
            album=payload.get("album"),
            duration=float(duration) if duration is not None else None,
            recording_id=payload.get("recording_id"),
            origin=origin_of(request),
            album_key=request.album_key,
            state=QUEUED,
            source_index=0,
            created_at=now(),
            updated_at=now(),
        )
        session.add(row)
        try:
            await session.flush()
        except IntegrityError:
            # Another admission of the same request stored its row in the meantime: it's admitted.
            await session.rollback()
            return
        video_url = payload.get("video_url")
        if video_url:
            attempt = DownloaderAttempt(
                request_id=row.id, source=youtube.SOURCE, file=video_url, created_at=now()
            )
            session.add(attempt)
            await session.flush()
            row.current_attempt_id = attempt.id
            row.bytes_done = 0
            row.progressed_at = now()
        await session.commit()
    supervisor.wake()


def register_download_job(queue: JobQueue) -> None:
    """Fulfil Download requests: with this registered, the Library and Discovery offer them."""
    queue.register(DOWNLOAD_JOB, admit)
