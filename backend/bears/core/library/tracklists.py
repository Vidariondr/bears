"""Getting tracklists: after each Library scan, a background job fetches the tracklist of every
album linked by its tags (`musicbrainz_albumid`) that has none cached, so its Release and Missing
track counts, the Missing filter and Library Candidates work without the album being opened.

Albums linked by hand cache their tracklist when linked; unlinked ones are Link all's. One job at
a time, in its own lane, its MusicBrainz calls background calls paced by `bears.core.http`, so an
album the user opens is fetched first. A scan finishing while the job runs queues nothing: the
job looks again for albums to fetch before it ends. A Release that fails is skipped and tried
after the next scan; one MusicBrainz says doesn't exist is recorded on its link
(`not_found_at`) and not asked for again. Cached tracklists are never fetched again here."""

import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from bears.core.db import async_session
from bears.core.jobs import JobProgress, JobQueue, current_job
from bears.core.library.models import LibraryReleaseLink, LibraryReleaseTracklist
from bears.core.library.releases import TracklistUnavailable, load_tracklist

logger = logging.getLogger(__name__)

JOB = "library.tracklists"
_NOT_FOUND = (400, 404)  # MusicBrainz: a malformed or unknown Release id


def _wanted():
    cached = (
        select(LibraryReleaseTracklist.link_id)
        .where(LibraryReleaseTracklist.link_id == LibraryReleaseLink.id)
        .exists()
    )
    return (
        select(LibraryReleaseLink.id, LibraryReleaseLink.album_key)
        .where(
            LibraryReleaseLink.origin == "tags",
            LibraryReleaseLink.source == "musicbrainz",
            LibraryReleaseLink.not_found_at.is_(None),
            ~cached,
        )
        .order_by(LibraryReleaseLink.id)
    )


def _not_found(exc: TracklistUnavailable) -> bool:
    cause = exc.__cause__
    return isinstance(cause, httpx.HTTPStatusError) and cause.response.status_code in _NOT_FOUND


async def _fetch(link_id: int, key: str) -> None:
    async with async_session() as session:
        try:
            await load_tracklist(session, key)
        except TracklistUnavailable as exc:
            if not _not_found(exc):
                logger.warning("Getting tracklists: skipped %s", exc)
                return
            logger.warning("Getting tracklists: not found, not asked again: %s", exc)
            link = await session.get(LibraryReleaseLink, link_id, populate_existing=True)
            if link is not None:
                link.not_found_at = datetime.now(UTC)
                await session.commit()


async def run_tracklists_job(payload: dict) -> None:
    job = current_job()
    tried: set[int] = set()
    done = 0
    while True:
        async with async_session() as session:
            todo = [(i, k) for i, k in (await session.execute(_wanted())).all() if i not in tried]
        if not todo:
            return
        total = done + len(todo)
        for link_id, key in todo:
            job.report(done, total, f"{done:,} of {total:,}")
            try:
                await _fetch(link_id, key)
            except Exception:
                logger.exception("Getting tracklists: album %r failed", key)
            tried.add(link_id)
            done += 1
        job.report(done, total, f"{done:,} of {total:,}")


def register_tracklists_job(queue: JobQueue) -> None:
    queue.register(JOB, run_tracklists_job, lane=JOB)


async def request_tracklists(queue: JobQueue) -> None:
    """Queue the job when a tags-linked album has no tracklist cached; a no-op while one is
    queued or running."""
    if await queue.active_job(JOB) is not None:
        return
    async with async_session() as session:
        if (await session.execute(_wanted().limit(1))).first() is None:
            return
    await queue.enqueue(JOB, {})


async def tracklists_progress(queue: JobQueue) -> JobProgress | None:
    """The job's albums done / total while it is queued or running; None otherwise."""
    active = await queue.active_job(JOB)
    if active is None:
        return None
    return queue.progress(active.id) or JobProgress(0, None, "")
