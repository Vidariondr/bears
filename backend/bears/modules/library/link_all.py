"""Link all albums: a user-started job that proposes a Release for every unlinked album it is
confident about (a Proposed Release, `bears.core.library.proposals`), never linking anything
itself; the user confirms proposals in bulk ("Link checked").

Per album, MusicBrainz first, then Deezer only when MusicBrainz has no confident match: a fielded
search (as Find Release), then the tracklists of at most `MAX_LOOKUPS` results with at least as
many tracks as the album has files. A Release fits when every file is one of its tracks by
position alone (same disc and track number, title and length: `match_tracks(strict=True)`); it
may have more tracks (they become Missing tracks). Among fitting Releases the fewest tracks win;
when several are left and share their recordings, one stands for them all ("1 of N identical
editions": Official first, then the files' year, then the earliest); when they differ the album
is ambiguous, kept with its search results for hand linking. Calls are background calls, paced by
`bears.core.http` (about 6 s an album on MusicBrainz).

One run at a time, in its own job lane. Each album's outcome is saved as soon as it is known, so
a cancelled or interrupted run (re-queued at the next start) carries on where it stopped: an
album already tried is skipped, unless the run retries skipped ones, and then only those tried
before the run began."""

import logging
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core import http
from bears.core.db import async_session
from bears.core.jobs import JobCancelled, JobProgress, JobQueue, current_job
from bears.core.library import (
    LibraryAlbum,
    LibraryProposedRelease,
    LibraryReleaseLink,
    LibraryTrack,
    Tracklist,
    TracklistUnavailable,
    fetch_tracklist,
    fingerprint,
    match_tracks,
    save_proposal,
)
from bears.core.library.grouping import _normalised
from bears.modules.library import release_search
from bears.modules.library.release_search import ReleaseResult

logger = logging.getLogger(__name__)

LINK_ALL_JOB = "library.link_all"
MAX_LOOKUPS = 5


# --- Choosing among fitting Releases (pure) ---------------------------------------------------


@dataclass(frozen=True)
class Candidate:
    result: ReleaseResult
    tracklist: Tracklist


@dataclass(frozen=True)
class Choice:
    """What one source gave: a confident Release (`chosen`, standing for `editions` identical
    ones), or several fitting Releases that differ (`ambiguous`), or nothing that fits."""

    chosen: Candidate | None = None
    editions: int = 0
    ambiguous: bool = False


def _recordings(tracklist: Tracklist) -> list[tuple]:
    """The Release's recordings in order: by recording id, else ISRC, else title."""
    return [
        (t.disc, t.position, t.recording_id or t.isrc or _normalised(t.title))
        for t in sorted(tracklist.tracks, key=lambda t: (t.disc, t.position))
    ]


def _year(date: str | None) -> int | None:
    return int(date[:4]) if date and date[:4].isdigit() else None


def choose(fitting: list[Candidate], year: int | None) -> Choice:
    """The Release to propose among those the files fit (see the module docstring)."""
    if not fitting:
        return Choice()
    fewest = min(len(c.tracklist.tracks) for c in fitting)
    left = [c for c in fitting if len(c.tracklist.tracks) == fewest]
    if len({tuple(_recordings(c.tracklist)) for c in left}) > 1:
        return Choice(ambiguous=True)

    def preference(item: tuple[int, Candidate]) -> tuple:
        order, candidate = item
        date = candidate.tracklist.date or candidate.result.date
        return (
            (candidate.tracklist.status or candidate.result.status) != "Official",
            year is None or _year(date) != year,
            date is None,
            date or "",
            order,
        )

    _, chosen = min(enumerate(left), key=preference)
    return Choice(chosen=chosen, editions=len(left))


# --- One album --------------------------------------------------------------------------------


@dataclass
class _SourceOutcome:
    choice: Choice = field(default_factory=Choice)
    results: list[ReleaseResult] = field(default_factory=list)
    failed: bool = False  # a call failed: what was found may not be all there is


async def _try_source(
    source: str, artist: str, album: str, tracks: list[LibraryTrack], year: int | None
) -> _SourceOutcome:
    outcome = _SourceOutcome()
    try:
        found = await release_search.search_source(source, artist, album)
    except Exception as exc:
        logger.warning("Link all: search at %s failed: %s", source, http.describe_error(exc))
        outcome.failed = True
        return outcome
    outcome.results = release_search.rank(found, len(tracks), year)
    big_enough = [
        r for r in outcome.results if r.track_count is not None and r.track_count >= len(tracks)
    ]
    fitting = []
    for result in big_enough[:MAX_LOOKUPS]:
        try:
            tracklist = await fetch_tracklist(result.source, result.release_id)
        except TracklistUnavailable as exc:
            logger.warning("Link all: %s", exc)
            outcome.failed = True
            continue
        if not match_tracks(tracks, tracklist.tracks, strict=True).unmatched:
            fitting.append(Candidate(result, tracklist))
    outcome.choice = choose(fitting, year)
    return outcome


async def propose(key: str) -> bool:
    """Look for the album's Release and save what was found. False when nothing was saved: the
    album is gone or linked, changed meanwhile, or a source failed before anything confident
    was found (it is tried again next run)."""
    async with async_session() as session:
        album = await session.scalar(select(LibraryAlbum).where(LibraryAlbum.key == key))
        linked = await session.scalar(
            select(LibraryReleaseLink.id).where(LibraryReleaseLink.album_key == key)
        )
        if album is None or linked is not None:
            return False
        tracks = list(
            await session.scalars(select(LibraryTrack).where(LibraryTrack.album_key == key))
        )
        artist, title, year = (
            (album.album_artist or "").strip(),
            (album.album or "").strip(),
            album.year,
        )
    proposed_from = fingerprint(tracks)

    results: list[ReleaseResult] = []
    failed = ambiguous = False
    chosen: Choice | None = None
    if title and tracks:
        for source in release_search.SOURCE_NAMES:  # MusicBrainz, then Deezer
            outcome = await _try_source(source, artist, title, tracks, year)
            results += outcome.results
            failed |= outcome.failed
            if outcome.choice.chosen is not None:
                chosen = outcome.choice
                break
            ambiguous |= outcome.choice.ambiguous

    async with async_session() as session:
        if chosen is not None and chosen.chosen is not None:
            candidate = chosen.chosen
            return await save_proposal(
                session,
                key,
                proposed_from,
                "confident",
                source=candidate.result.source,
                release_id=candidate.result.release_id,
                tracklist=candidate.tracklist,
                editions=chosen.editions,
                missing_count=len(candidate.tracklist.tracks) - len(tracks),
            )
        if failed:
            return False
        if ambiguous:
            ranked = release_search.rank(results, len(tracks), year)
            return await save_proposal(
                session, key, proposed_from, "ambiguous", results=[asdict(r) for r in ranked]
            )
        return await save_proposal(session, key, proposed_from, "none")


# --- The job ----------------------------------------------------------------------------------


def _to_try(retry_skipped: bool, since: datetime):
    """Albums with no link and nothing found for them yet; with `retry_skipped`, also those
    tried without a confident result before `since`."""
    unlinked = (
        ~select(LibraryReleaseLink.id)
        .where(LibraryReleaseLink.album_key == LibraryAlbum.key)
        .exists()
    )
    untried = (
        ~select(LibraryProposedRelease.id)
        .where(LibraryProposedRelease.album_key == LibraryAlbum.key)
        .exists()
    )
    if not retry_skipped:
        return unlinked & untried
    retry = (
        select(LibraryProposedRelease.id)
        .where(
            LibraryProposedRelease.album_key == LibraryAlbum.key,
            LibraryProposedRelease.kind != "confident",
            LibraryProposedRelease.tried_at < since,
        )
        .exists()
    )
    return unlinked & or_(untried, retry)


async def _tried_since(session: AsyncSession, since: datetime) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(LibraryProposedRelease)
            .where(LibraryProposedRelease.tried_at >= since)
        )
        or 0
    )


async def run_link_all(payload: dict) -> None:
    job = current_job()
    since = datetime.fromisoformat(payload["started_at"])
    retry_skipped = bool(payload.get("retry_skipped"))
    async with async_session() as session:
        keys = list(
            await session.scalars(
                select(LibraryAlbum.key)
                .where(_to_try(retry_skipped, since))
                .order_by(LibraryAlbum.id)
            )
        )
        done = await _tried_since(session, since)  # by this run, before a restart
    total = done + len(keys)
    job.report(done, total, f"{done:,} / {total:,} albums")
    for key in keys:
        if job.cancelled:
            raise JobCancelled
        try:
            await propose(key)
        except Exception:
            logger.exception("Link all: album %r failed", key)
        done += 1
        job.report(done, total, f"{done:,} / {total:,} albums")


def register_link_all_job(queue: JobQueue) -> None:
    queue.register(LINK_ALL_JOB, run_link_all, lane=LINK_ALL_JOB)


async def start(queue: JobQueue, retry_skipped: bool = False) -> tuple[str, bool]:
    """Queue a Link all run; a no-op while one is queued or running. Returns its job id and
    whether this call started it."""
    active = await queue.active_job(LINK_ALL_JOB)
    if active is not None:
        return active.id, False
    payload = {"retry_skipped": retry_skipped, "started_at": datetime.now(UTC).isoformat()}
    return await queue.enqueue(LINK_ALL_JOB, payload), True


async def cancel(queue: JobQueue) -> bool:
    """Stop the running Link all between albums (or drop it while queued). False when none."""
    active = await queue.active_job(LINK_ALL_JOB)
    if active is None:
        return False
    if queue.cancel(active.id):
        return True
    return await queue.cancel_queued(active.id)


@dataclass(frozen=True)
class LinkAllStatus:
    running: bool
    progress: JobProgress | None
    proposed: int  # albums with a confident or ambiguous proposal, not linked
    skipped: int  # albums tried without a confident result (a retry tries them again)


async def status(session: AsyncSession, queue: JobQueue) -> LinkAllStatus:
    active = await queue.active_job(LINK_ALL_JOB)
    counts = dict(
        (
            await session.execute(
                select(LibraryProposedRelease.kind, func.count())
                .where(
                    ~select(LibraryReleaseLink.id)
                    .where(LibraryReleaseLink.album_key == LibraryProposedRelease.album_key)
                    .exists()
                )
                .group_by(LibraryProposedRelease.kind)
            )
        ).all()
    )
    return LinkAllStatus(
        running=active is not None,
        progress=queue.progress(active.id) if active is not None else None,
        proposed=counts.get("confident", 0) + counts.get("ambiguous", 0),
        skipped=counts.get("none", 0) + counts.get("ambiguous", 0),
    )
