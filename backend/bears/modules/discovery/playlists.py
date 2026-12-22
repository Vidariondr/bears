"""ListenBrainz Playlists (GLOSSARY.md "Playlist", "Playlist series"): the check that stores each
new Playlist of the three series with its tracks, and the rows Discovery's home shows.

ListenBrainz keeps only a few editions of each series, so Bears' own copy is the history: a
check (`discovery.refresh`, at startup, daily, on Refresh and when the username changes) lists
what ListenBrainz has for the user and fetches only the Playlists not stored yet. A stored
Playlist is never fetched again. A failed check leaves what's stored and its message becomes the
home's one-line notice until the next check succeeds."""

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core import http
from bears.core.db import async_session
from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.core.metadata_apis import coverartarchive, listenbrainz
from bears.core.models import Job
from bears.core.settings_store import get_setting, set_setting
from bears.modules.discovery.in_library import LibraryIndex, library_index
from bears.modules.discovery.models import (
    DeletedDiscoveryPlaylist,
    DiscoveryPlaylist,
    DiscoveryPlaylistTrack,
)

logger = logging.getLogger(__name__)

REFRESH_JOB = "discovery.refresh"
USERNAME_KEY = "discovery.listenbrainz_username"
# The home's row order and hidden series (Edit rows), as JSON {"order": [key], "hidden": [key]}.
# Not in settings_store.DEFAULTS: Settings has no field for it, and no value means SERIES' order.
ROWS_KEY = "discovery.rows"
# How many covers a card's mosaic shows.
CARD_COVERS = 4

_PLAYLIST_EXTENSION = "https://musicbrainz.org/doc/jspf#playlist"
_TRACK_EXTENSION = "https://musicbrainz.org/doc/jspf#track"


@dataclass(frozen=True)
class Series:
    """A Playlist series: `key` is ListenBrainz's `source_patch` for it."""

    key: str
    name: str
    blurb: str


# The series Discovery shows, in their default row order.
SERIES: tuple[Series, ...] = (
    Series(
        "weekly-exploration",
        "Weekly Exploration",
        "Tracks you have not heard, picked from your listening. New every Monday.",
    ),
    Series("weekly-jams", "Weekly Jams", "Tracks you already like, mixed up. New every Monday."),
    Series(
        "daily-jams", "Daily Jams", "A short daily mix of your favourites and their neighbours."
    ),
)


class CheckFailed(Exception):
    """A check couldn't get the Playlists from ListenBrainz; the message is for the user."""


class InvalidRows(ValueError):
    """An Edit rows save that doesn't list each series once; the message is for the user."""


async def row_layout(session: AsyncSession) -> list[tuple[Series, bool]]:
    """Every series in row order, each with whether it's hidden. A series the stored order
    doesn't name (none stored yet, or one added later) goes at the end, shown."""
    try:
        stored = json.loads(await get_setting(session, ROWS_KEY, "{}"))
    except ValueError:
        stored = {}
    by_key = {s.key: s for s in SERIES}
    order = [key for key in dict.fromkeys(stored.get("order") or []) if key in by_key]
    order += [s.key for s in SERIES if s.key not in order]
    hidden = set(stored.get("hidden") or [])
    return [(by_key[key], key in hidden) for key in order]


async def save_row_layout(
    session: AsyncSession, queue: JobQueue, order: list[str], hidden: list[str]
) -> None:
    """Store the row order and hidden set. Showing a hidden series checks ListenBrainz right
    away; its stored Playlists were kept while it was hidden."""
    keys = {s.key for s in SERIES}
    if sorted(order) != sorted(keys) or not set(hidden) <= keys:
        raise InvalidRows("Each row must be listed once, by its name.")
    was_hidden = {s.key for s, is_hidden in await row_layout(session) if is_hidden}
    await set_setting(
        session, ROWS_KEY, json.dumps({"order": order, "hidden": sorted(set(hidden))})
    )
    if was_hidden - set(hidden):
        await request_refresh(queue)


async def checked_series(session: AsyncSession) -> tuple[Series, ...]:
    """The series a check stores and the home shows, in row order: hidden ones are left out."""
    return tuple(s for s, hidden in await row_layout(session) if not hidden)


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


def _failure(exc: Exception, username: str) -> CheckFailed:
    logger.warning("ListenBrainz check failed: %s", http.describe_error(exc))
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404:
        return CheckFailed(
            f'ListenBrainz has no user "{username}": check the username in Settings.'
        )
    return CheckFailed("Couldn't reach ListenBrainz, so these playlists may be out of date.")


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
        except Exception as exc:
            raise _failure(exc, username) from exc
        # Stored ones, and deleted ones: a deleted Playlist stays deleted while LB lists it.
        stored = set((await session.execute(select(DiscoveryPlaylist.mbid))).scalars())
        stored |= set((await session.execute(select(DeletedDiscoveryPlaylist.mbid))).scalars())
        for entry in listed.get("playlists") or []:
            playlist = entry.get("playlist") or {}
            mbid = _last_segment(playlist.get("identifier"))
            if _source_patch(playlist) not in series or not mbid or mbid in stored:
                continue
            try:
                tracks = ((await listenbrainz.get_playlist(mbid)).get("playlist") or {}).get(
                    "track"
                ) or []
            except Exception as exc:
                raise _failure(exc, username) from exc
            row = DiscoveryPlaylist(
                mbid=mbid,
                series=_source_patch(playlist),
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
    """Queue a check; a no-op while one is queued or running. Returns its job id and whether this
    call started it."""
    active = await queue.active_job(REFRESH_JOB)
    if active is not None:
        return active.id, False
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


async def _last_check(session: AsyncSession) -> Job | None:
    return (
        await session.execute(
            select(Job)
            .where(Job.type == REFRESH_JOB, Job.status.in_(("done", "failed")))
            .order_by(Job.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


def _cover(track: DiscoveryPlaylistTrack) -> str | None:
    return coverartarchive.release_image_url(track.caa_release_mbid, track.caa_id)


def _library_track_id(library: LibraryIndex, track: DiscoveryPlaylistTrack) -> int | None:
    return library.match(track.recording_mbid, track.artist, track.title)


def _card(
    playlist: DiscoveryPlaylist, tracks: list[DiscoveryPlaylistTrack], library: LibraryIndex
) -> dict:
    covers: list[str] = []
    for track in tracks:
        url = _cover(track)
        if url and url not in covers:
            covers.append(url)
        if len(covers) == CARD_COVERS:
            break
    return {
        "id": playlist.id,
        "mbid": playlist.mbid,
        "series": playlist.series,
        "date": playlist.date.replace(tzinfo=UTC).isoformat(),
        "new": not playlist.opened,
        "track_count": len(tracks),
        "in_library": sum(_library_track_id(library, t) is not None for t in tracks),
        "covers": covers,
    }


class PlaylistNotFound(Exception):
    """No stored Playlist has that id (never stored, or deleted)."""


async def _playlist(session: AsyncSession, playlist_id: int) -> DiscoveryPlaylist:
    playlist = await session.get(DiscoveryPlaylist, playlist_id)
    if playlist is None:
        raise PlaylistNotFound(playlist_id)
    return playlist


async def _tracks(session: AsyncSession, playlist_id: int) -> list[DiscoveryPlaylistTrack]:
    return list(
        (
            await session.execute(
                select(DiscoveryPlaylistTrack)
                .where(DiscoveryPlaylistTrack.playlist_id == playlist_id)
                .order_by(DiscoveryPlaylistTrack.position)
            )
        ).scalars()
    )


def _request(state: download_requests.RequestState | None) -> dict | None:
    if state is None:
        return None
    return {"id": state.id, "status": state.status, "error": state.error}


async def playlist_page(
    session: AsyncSession, playlist_id: int, *, downloads_available: bool = False
) -> dict:
    """A Playlist's own page: its card, its series' name, whether tracks can be picked to
    download (`downloads_available`), and its tracks in order, each with its cover thumbnail
    (None: none), the Library track it is (`library_track_id`, None: not in the Library) and its
    latest Download request's state (`request`, None: none to show; shared by the same track in
    every Playlist). Raises `PlaylistNotFound`."""
    playlist = await _playlist(session, playlist_id)
    tracks = await _tracks(session, playlist.id)
    library = await library_index(session)
    requests = await download_requests.discovery_request_states(
        session, [(t.recording_mbid, t.artist, t.title) for t in tracks]
    )
    series = next((s for s in SERIES if s.key == playlist.series), None)
    return {
        **_card(playlist, tracks, library),
        "name": series.name if series else playlist.series,
        "downloads_available": downloads_available,
        "tracks": [
            {
                "id": track.id,
                "position": track.position,
                "title": track.title,
                "artist": track.artist,
                "album": track.album,
                "duration": track.duration,
                "recording_mbid": track.recording_mbid,
                "cover": _cover(track),
                "library_track_id": _library_track_id(library, track),
                "request": _request(request),
            }
            for track, request in zip(tracks, requests, strict=True)
        ],
    }


class NotPickable(Exception):
    """A picked track is already In Library; the message is for the user."""


class PickGone(Exception):
    """A picked track isn't one of the Playlist's (any more)."""


async def request_downloads(
    session: AsyncSession, queue: JobQueue, playlist_id: int, track_ids: list[int]
) -> None:
    """One Download request per picked track of the Playlist (a track already requested keeps
    the request on its way). Raises `PlaylistNotFound`, `PickGone` when a track isn't the
    Playlist's, `NotPickable` when one is In Library (Redownload is the Library's)."""
    playlist = await _playlist(session, playlist_id)
    by_id = {t.id: t for t in await _tracks(session, playlist.id)}
    if any(track_id not in by_id for track_id in track_ids):
        raise PickGone(playlist_id)
    picked = [by_id[track_id] for track_id in dict.fromkeys(track_ids)]
    library = await library_index(session)
    if any(_library_track_id(library, t) is not None for t in picked):
        raise NotPickable("This track is already in the Library.")
    for track in picked:
        await download_requests.request_discovery(
            session,
            queue,
            artist=track.artist,
            title=track.title,
            album=track.album,
            duration=track.duration,
            recording_id=track.recording_mbid,
        )


async def mark_opened(session: AsyncSession, playlist_id: int) -> None:
    """The user opened the Playlist: it loses its "New" mark for good. Raises
    `PlaylistNotFound`."""
    playlist = await _playlist(session, playlist_id)
    if not playlist.opened:
        playlist.opened = True
        await session.commit()


class UnknownSeries(Exception):
    """No Playlist series has that key."""


async def _delete(session: AsyncSession, doomed: list[DiscoveryPlaylist]) -> None:
    """Delete the Playlists with their tracks (SQLite doesn't enforce the FK's cascade here) and
    remember their MBIDs, so a later check skips them."""
    # Download requests made from these Playlists go on: they don't point at a Playlist or its
    # tracks, only at the track's recording MBID and artist + title.
    if not doomed:
        return
    await session.execute(
        delete(DiscoveryPlaylistTrack).where(
            DiscoveryPlaylistTrack.playlist_id.in_([p.id for p in doomed])
        )
    )
    deleted_at = datetime.now(UTC)
    for playlist in doomed:
        await session.merge(DeletedDiscoveryPlaylist(mbid=playlist.mbid, deleted_at=deleted_at))
        await session.delete(playlist)
    await session.commit()


async def delete_playlist(session: AsyncSession, playlist_id: int) -> None:
    """Delete a Playlist for good. Raises `PlaylistNotFound`."""
    await _delete(session, [await _playlist(session, playlist_id)])


async def delete_opened(session: AsyncSession, series_key: str) -> int:
    """Delete every opened Playlist of a series for good; returns how many. Raises
    `UnknownSeries`."""
    if series_key not in {s.key for s in SERIES}:
        raise UnknownSeries(series_key)
    doomed = list(
        (
            await session.execute(
                select(DiscoveryPlaylist).where(
                    DiscoveryPlaylist.series == series_key, DiscoveryPlaylist.opened.is_(True)
                )
            )
        ).scalars()
    )
    await _delete(session, doomed)
    return len(doomed)


async def home_rows(session: AsyncSession, queue: JobQueue) -> dict:
    """Discovery's home: the username, whether a check is running, the last check's failure
    (None once one succeeds), one row per shown series with its Playlists, newest first, and
    `layout`: every series in row order with whether it's hidden (the Edit rows panel)."""
    layout = await row_layout(session)
    series = [s for s, hidden in layout if not hidden]
    playlists = (
        await session.execute(
            select(DiscoveryPlaylist)
            .where(DiscoveryPlaylist.series.in_([s.key for s in series]))
            .order_by(DiscoveryPlaylist.date.desc(), DiscoveryPlaylist.id.desc())
        )
    ).scalars()
    tracks: dict[int, list[DiscoveryPlaylistTrack]] = {}
    for track in (
        await session.execute(
            select(DiscoveryPlaylistTrack).order_by(
                DiscoveryPlaylistTrack.playlist_id, DiscoveryPlaylistTrack.position
            )
        )
    ).scalars():
        tracks.setdefault(track.playlist_id, []).append(track)
    library = await library_index(session)
    by_series: dict[str, list[dict]] = {s.key: [] for s in series}
    for playlist in playlists:
        by_series[playlist.series].append(_card(playlist, tracks.get(playlist.id, []), library))
    last = await _last_check(session)
    return {
        "username": (await get_setting(session, USERNAME_KEY)).strip(),
        "checking": await queue.active_job(REFRESH_JOB) is not None,
        "notice": last.error if last is not None and last.status == "failed" else None,
        "rows": [
            {"series": s.key, "name": s.name, "blurb": s.blurb, "playlists": by_series[s.key]}
            for s in series
        ],
        "layout": [{"series": s.key, "name": s.name, "hidden": hidden} for s, hidden in layout],
    }
