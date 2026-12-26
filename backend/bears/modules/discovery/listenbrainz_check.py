"""The check that stores each new Playlist of the checked series from ListenBrainz with its tracks.

ListenBrainz keeps only a few editions of each series, so Bears' own copy is the history: a
check (`discovery.refresh`, at startup, daily, on Refresh, when the username changes and when a
hidden series is shown again) lists what ListenBrainz has for the user and fetches only the
Playlists not stored yet. A stored Playlist is never fetched again, and a deleted one stays
deleted. A failed check leaves what's stored and its message becomes the home's one-line notice
until the next check succeeds.

The stored Playlists are one user's: a check for a different username first drops them all (and
the deleted ones' MBIDs), and until then the home shows none (`shows_stored`). Clearing the
username only hides them, so setting the same one back brings them back."""

import asyncio
import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core import http
from bears.core.db import async_session
from bears.core.jobs import JobFailed, JobQueue
from bears.core.metadata_apis import listenbrainz
from bears.core.models import Job, Setting
from bears.core.settings_store import get_setting
from bears.modules.discovery.models import (
    DeletedDiscoveryPlaylist,
    DiscoveryPlaylist,
    DiscoveryPlaylistTrack,
)
from bears.modules.discovery.series import checked_series

logger = logging.getLogger(__name__)

REFRESH_JOB = "discovery.refresh"
USERNAME_KEY = "discovery.listenbrainz_username"
# Whose Playlists are stored: the username of the check that stored them (not a user setting).
OWNER_KEY = "discovery.playlists_username"

_PLAYLIST_EXTENSION = "https://musicbrainz.org/doc/jspf#playlist"
_TRACK_EXTENSION = "https://musicbrainz.org/doc/jspf#track"


class CheckFailed(JobFailed):
    """A check couldn't get the Playlists from ListenBrainz; the message is for the user."""


def _source_patch(playlist: dict) -> str | None:
    extension = playlist.get("extension") or {}
    metadata = (extension.get(_PLAYLIST_EXTENSION) or {}).get("additional_metadata") or {}
    return (metadata.get("algorithm_metadata") or {}).get("source_patch")


def _last_segment(url: str | None) -> str | None:
    return url.rstrip("/").rsplit("/", 1)[-1] if url else None


def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC).replace(tzinfo=None)


def _track_row(position: int, track: dict) -> DiscoveryPlaylistTrack:
    extension = track.get("extension") or {}
    metadata = (extension.get(_TRACK_EXTENSION) or {}).get("additional_metadata") or {}
    identifiers = track.get("identifier") or []
    if isinstance(identifiers, str):
        identifiers = [identifiers]
    duration_ms = track.get("duration")
    return DiscoveryPlaylistTrack(
        position=position,
        title=track.get("title") or "",
        artist=track.get("creator") or "",
        album=track.get("album") or None,
        duration=round(duration_ms / 1000) if duration_ms else None,
        recording_mbid=_last_segment(identifiers[0]) if identifiers else None,
        caa_release_mbid=metadata.get("caa_release_mbid") or None,
        caa_id=metadata.get("caa_id") or None,
    )


# A request that failed (after its one retry); anything else is a bug and keeps its traceback.
_REQUEST_FAILED = (httpx.HTTPError, listenbrainz.NotJson)


def _failure(exc: Exception, username: str) -> CheckFailed:
    logger.warning("ListenBrainz check failed: %s", http.describe_error(exc))
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404:
        return CheckFailed(
            f'ListenBrainz has no user "{username}": check the username in Settings.'
        )
    return CheckFailed("Couldn't reach ListenBrainz, so these playlists may be out of date.")


def _same_user(a: str, b: str) -> bool:
    # ListenBrainz usernames don't depend on case.
    return a.casefold() == b.casefold()


async def _owner(session: AsyncSession) -> Setting | None:
    return (
        await session.execute(select(Setting).where(Setting.key == OWNER_KEY))
    ).scalar_one_or_none()


async def shows_stored(session: AsyncSession, username: str) -> bool:
    """Whether the stored Playlists are `username`'s, so the home shows them. Before any check
    recorded whose they are (stored by an older Bears), they're taken as the current user's."""
    owner = await _owner(session)
    return owner is None or _same_user(owner.value, username)


async def _claim(session: AsyncSession, username: str) -> None:
    """Make the stored Playlists `username`'s: another user's are dropped with their tracks and
    the deleted ones' MBIDs (SQLite doesn't enforce the FK's cascade here)."""
    owner = await _owner(session)
    if owner is not None and _same_user(owner.value, username):
        return
    if owner is not None:
        await session.execute(delete(DiscoveryPlaylistTrack))
        await session.execute(delete(DiscoveryPlaylist))
        await session.execute(delete(DeletedDiscoveryPlaylist))
        owner.value = username
    else:
        session.add(Setting(key=OWNER_KEY, value=username))
    await session.commit()


async def check_listenbrainz() -> None:
    """Store every Playlist of a checked series that ListenBrainz lists and Bears hasn't stored.
    No username: nothing to check."""
    async with async_session() as session:
        username = (await get_setting(session, USERNAME_KEY)).strip()
        if not username:
            return
        series = {s.key for s in await checked_series(session)}
        try:
            listed = await listenbrainz.created_for(username)
        except _REQUEST_FAILED as exc:
            raise _failure(exc, username) from exc
        # Only once ListenBrainz answered: a username it doesn't know keeps the history.
        await _claim(session, username)
        # Stored ones, and deleted ones: a deleted Playlist stays deleted while LB lists it.
        stored = set((await session.execute(select(DiscoveryPlaylist.mbid))).scalars())
        stored |= set((await session.execute(select(DeletedDiscoveryPlaylist.mbid))).scalars())
        for entry in listed.get("playlists") or []:
            playlist = entry.get("playlist") or {}
            mbid = _last_segment(playlist.get("identifier"))
            source_patch = _source_patch(playlist)
            if source_patch not in series or not mbid or mbid in stored:
                continue
            try:
                tracks = ((await listenbrainz.get_playlist(mbid)).get("playlist") or {}).get(
                    "track"
                ) or []
            except _REQUEST_FAILED as exc:
                raise _failure(exc, username) from exc
            row = DiscoveryPlaylist(
                mbid=mbid,
                series=source_patch,
                date=_utc(playlist["date"]),
                opened=False,
                created_at=datetime.now(UTC),
            )
            session.add(row)
            await session.flush()
            for position, track in enumerate(tracks):
                track_row = _track_row(position, track)
                track_row.playlist_id = row.id
                session.add(track_row)
            # One at a time: a check that fails later keeps the Playlists stored before it.
            await session.commit()
            stored.add(mbid)


async def _run_refresh_job(payload: dict) -> None:
    try:
        await check_listenbrainz()
    except CheckFailed:
        raise
    except Exception as exc:
        # A reply Bears can't read: the job's error is the home's notice, so keep it plain.
        logger.exception("ListenBrainz check failed")
        raise CheckFailed("Couldn't read ListenBrainz's playlists; try Refresh later.") from exc


def register_refresh_job(queue: JobQueue) -> None:
    # Its own lane, so a check doesn't wait behind matching or a Library scan.
    queue.register(REFRESH_JOB, _run_refresh_job, lane=REFRESH_JOB)


async def request_refresh(queue: JobQueue) -> tuple[str, bool]:
    """Queue a check; a no-op while one is queued (it hasn't read the settings yet). One that is
    running already read the username and hidden series, so a change since needs a check of its
    own: another is queued behind it (the lane runs them one at a time). Returns the queued job's
    id and whether this call queued it."""
    queued = await queue.queued_job(REFRESH_JOB)
    if queued is not None:
        return queued.id, False
    return await queue.enqueue(REFRESH_JOB, {}), True


async def refresh_on_schedule(queue: JobQueue, interval: float) -> None:
    """Check now, then every `interval` seconds (0: only now)."""
    while True:
        try:
            await request_refresh(queue)
        except Exception:
            logger.exception("could not queue the ListenBrainz check")
        if interval <= 0:
            return
        await asyncio.sleep(interval)


async def checking(queue: JobQueue) -> bool:
    """Whether a check is queued or running."""
    return await queue.active_job(REFRESH_JOB) is not None


async def last_failure(session: AsyncSession) -> str | None:
    """The last finished check's error (the home's notice); None once one succeeds."""
    last = (
        await session.execute(
            select(Job)
            .where(Job.type == REFRESH_JOB, Job.status.in_(("done", "failed")))
            .order_by(Job.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return last.error if last is not None and last.status == "failed" else None
