"""ListenBrainz Playlists in Bears (GLOSSARY.md "Playlist"): the rows Discovery's home shows, a
Playlist's own page, picking its tracks to download, and deleting Playlists. The check that
stores them is `listenbrainz_check`; the series and their row layout are `series`."""

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.core.metadata_apis import coverartarchive
from bears.core.settings_store import get_setting
from bears.modules.discovery.in_library import LibraryIndex, library_index
from bears.modules.discovery.listenbrainz_check import (
    USERNAME_KEY,
    checking,
    last_failure,
    request_refresh,
    shows_stored,
)
from bears.modules.discovery.models import (
    DeletedDiscoveryPlaylist,
    DiscoveryPlaylist,
    DiscoveryPlaylistTrack,
)
from bears.modules.discovery.series import SERIES_BY_KEY, row_layout, save_row_layout

# How many covers a card's mosaic shows.
CARD_COVERS = 4


async def edit_rows(
    session: AsyncSession, queue: JobQueue, order: list[str], hidden: list[str]
) -> None:
    """Edit rows: store the row order and hidden set (`series.save_row_layout`, which raises
    `InvalidRows`). Showing a hidden series checks ListenBrainz right away."""
    if await save_row_layout(session, order, hidden):
        await request_refresh(queue)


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
    (None: none), the Library track it is (`library_track_id`, None: not in the Library) with its
    file's format (`library_format`), and its latest Download request's state (`request`, None:
    none to show; shared by the same track in every Playlist). Raises `PlaylistNotFound`."""
    playlist = await _playlist(session, playlist_id)
    tracks = await _tracks(session, playlist.id)
    library = await library_index(session)
    requests = await download_requests.discovery_request_states(
        session, [(t.recording_mbid, t.artist, t.title) for t in tracks]
    )
    series = SERIES_BY_KEY.get(playlist.series)
    return {
        **_card(playlist, tracks, library),
        "name": series.name if series else playlist.series,
        "downloads_available": downloads_available,
        "tracks": [
            _page_track(track, library, request)
            for track, request in zip(tracks, requests, strict=True)
        ],
    }


def _page_track(
    track: DiscoveryPlaylistTrack,
    library: LibraryIndex,
    request: download_requests.RequestState | None,
) -> dict:
    library_id = _library_track_id(library, track)
    return {
        "id": track.id,
        "position": track.position,
        "title": track.title,
        "artist": track.artist,
        "album": track.album,
        "duration": track.duration,
        "recording_mbid": track.recording_mbid,
        "cover": _cover(track),
        "library_track_id": library_id,
        # The Library file's format ("flac"): a browser can't play every one (AIFF).
        "library_format": None if library_id is None else library.formats[library_id],
        "request": _request(request),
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
    if series_key not in SERIES_BY_KEY:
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
    username = (await get_setting(session, USERNAME_KEY)).strip()
    # Another user's, until a check for this username drops them.
    shown = [s.key for s in series] if await shows_stored(session, username) else []
    playlists = (
        await session.execute(
            select(DiscoveryPlaylist)
            .where(DiscoveryPlaylist.series.in_(shown))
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
    return {
        "username": username,
        "checking": await checking(queue),
        "notice": await last_failure(session),
        "rows": [
            {"series": s.key, "name": s.name, "blurb": s.blurb, "playlists": by_series[s.key]}
            for s in series
        ],
        "layout": [{"series": s.key, "name": s.name, "hidden": hidden} for s, hidden in layout],
    }
