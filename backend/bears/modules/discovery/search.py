"""Search: Discovery's box asks Deezer for artists, albums and tracks. A track is marked In
Library by normalised artist + title only (Deezer gives no recording MBID); an album card by album
artist + title against the Library's albums; an artist by the Library's album artists. The album
page lists Deezer's tracklist as track rows; the artist page its top 10 and its discography.
Nothing is stored: no history, no cache. Deezer signs its preview URLs and they expire, so a row's
clip is looked up by its Deezer track id when the user presses play (`deezer_preview`)."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core import http
from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.core.library.same_track import match_key
from bears.core.metadata_apis import deezer
from bears.modules.discovery.in_library import (
    LibraryAlbums,
    LibraryIndex,
    library_albums,
    library_index,
)

logger = logging.getLogger(__name__)

DISCOGRAPHY_TYPES = ("album", "ep", "single")  # Deezer's `compile` is left out


class DeezerUnreachable(Exception):
    """Deezer couldn't be asked, or answered an error; trying again may work."""


async def search(session: AsyncSession, query: str) -> dict:
    """Deezer's artists (`_artist_card`), albums (`_card`) and tracks (`_row`) for `query`, each
    in Deezer's order; the three searches run at once. Raises `DeezerUnreachable` when any
    fails."""
    try:
        with http.user_waiting():
            artist_body, album_body, track_body = await asyncio.gather(
                deezer.search_artist(query), deezer.search_album(query), deezer.search_track(query)
            )
    except Exception as exc:
        logger.warning("Deezer search failed: %s", http.describe_error(exc))
        raise DeezerUnreachable from exc
    found = [t for t in track_body.get("data") or [] if t.get("id") and t.get("title")]
    albums = [a for a in album_body.get("data") or [] if a.get("id") and a.get("title")]
    artists = [a for a in artist_body.get("data") or [] if a.get("id") and a.get("name")]
    library = await library_albums(session)
    return {
        "query": query,
        "artists": [_artist_card(artist, library) for artist in artists],
        "albums": [_card(album, library) for album in albums],
        "tracks": await _rows(session, found),
    }


def _artist_card(artist: dict, library: LibraryAlbums) -> dict:
    """What an artist picture needs: its Deezer id, name, picture, and whether the Library has
    that name as an album artist."""
    return {
        "deezer_id": artist["id"],
        "name": artist["name"],
        "picture": artist.get("picture_medium") or None,
        "in_library": library.has_artist(artist["name"]),
    }


async def artist_page(session: AsyncSession, artist_id: int) -> dict:
    """An artist's page: the artist card, Deezer's top 10 as rows (`top`; each row's album is
    Deezer's album of the track), and the discography as album cards with their year
    (`releases`): newest first as Deezer dates them (a remaster by its reissue), compilations
    left out. The artist, top and albums calls run at once; the albums follow Deezer's pages.
    Raises `DeezerUnreachable` (an unknown id is a Deezer error too)."""
    try:
        with http.user_waiting():
            artist, top_body, releases = await asyncio.gather(
                deezer.get_artist(artist_id),
                deezer.get_artist_top(artist_id, limit=10),
                deezer.get_artist_albums(artist_id),
            )
    except Exception as exc:
        logger.warning("Deezer artist lookup failed: %s", http.describe_error(exc))
        raise DeezerUnreachable from exc
    top = [t for t in top_body.get("data") or [] if t.get("id") and t.get("title")]
    own = {"id": artist.get("id"), "name": artist.get("name") or ""}
    shown = [
        r
        for r in releases
        if r.get("id") and r.get("title") and r.get("record_type") in DISCOGRAPHY_TYPES
    ]
    shown.sort(key=lambda r: _date(r.get("release_date")), reverse=True)
    library = await library_albums(session)
    return {
        **_artist_card({**artist, **own}, library),
        "top": await _rows(session, top),
        "releases": [
            {**_card({**r, "artist": own}, library), "year": _year(r.get("release_date"))}
            for r in shown
        ],
    }


def _date(release_date: str | None) -> str:
    """Deezer's `release_date` as a sortable string; "" (oldest) when missing or "0000-00-00"."""
    return release_date if _year(release_date) is not None else ""


def _card(album: dict, library: LibraryAlbums) -> dict:
    """What an album card needs: its Deezer id, title, artist, cover, record type, and whether
    the Library has an album of the same album artist + title."""
    artist = _artist(album)
    return {
        "deezer_id": album["id"],
        "title": album["title"],
        "artist": {"id": artist.get("id"), "name": artist.get("name") or ""},
        "cover": album.get("cover_medium") or None,
        "record_type": album.get("record_type") or None,
        "in_library": library.has_album(artist.get("name"), album["title"]),
    }


async def album_page(session: AsyncSession, album_id: int) -> dict:
    """An album's page: its Deezer id, title, artist, cover, record type, year, and its tracks as
    rows in Deezer's order (the album order; a multi-disc album is one list). When Deezer's
    embedded tracks stop short of the album, its paged tracklist is read too. Raises
    `DeezerUnreachable` (an unknown id is a Deezer error too)."""
    try:
        with http.user_waiting():
            album = await deezer.get_album(str(album_id))
            tracks = (album.get("tracks") or {}).get("data") or []
            if len(tracks) < (album.get("nb_tracks") or 0):
                tracks = await deezer.get_album_tracks(str(album_id))
    except Exception as exc:
        logger.warning("Deezer album lookup failed: %s", http.describe_error(exc))
        raise DeezerUnreachable from exc
    own = {
        "id": album.get("id"),
        "title": album.get("title"),
        "cover_medium": album.get("cover_medium"),
    }
    tracks = [
        t if t.get("album") else {**t, "album": own}
        for t in tracks
        if t.get("id") and t.get("title")
    ]
    artist = _artist(album)
    return {
        "deezer_id": album.get("id"),
        "title": album.get("title") or "",
        "artist": {"id": artist.get("id"), "name": artist.get("name") or ""},
        "cover": album.get("cover_medium") or None,
        "record_type": album.get("record_type") or None,
        "year": _year(album.get("release_date")),
        "tracks": await _rows(session, tracks),
    }


def _year(release_date: str | None) -> int | None:
    """The year of Deezer's `release_date` ("1989-04-17"); None when missing or "0000-00-00"."""
    head = (release_date or "")[:4]
    return int(head) if head.isdigit() and int(head) > 0 else None


async def _rows(session: AsyncSession, tracks: list[dict]) -> list[dict]:
    library = await library_index(session)
    requests = await download_requests.discovery_request_states(
        session, [(None, _artist(t).get("name") or "", t["title"]) for t in tracks]
    )
    return [_row(track, library, request) for track, request in zip(tracks, requests, strict=True)]


def _artist(track: dict) -> dict:
    return track.get("artist") or {}


def _request(state: download_requests.RequestState | None) -> dict | None:
    if state is None:
        return None
    return {"id": state.id, "status": state.status, "error": state.error}


def _row(
    track: dict, library: LibraryIndex, request: download_requests.RequestState | None
) -> dict:
    """What a track row needs: Deezer ids, names, the album cover, the length in seconds, its
    `match_key` (to find the same song on several rows), the Library track it is (None: not in
    the Library) with that file's format, and the latest Download request of the same song."""
    artist = _artist(track)
    album = track.get("album") or {}
    artist_name = artist.get("name") or ""
    library_id = library.match(None, artist_name, track["title"])
    return {
        "deezer_id": track["id"],
        "title": track["title"],
        "artist": {"id": artist.get("id"), "name": artist_name},
        "album": {
            "id": album.get("id"),
            "title": album.get("title"),
            "cover": album.get("cover_medium") or None,
        },
        "duration": track.get("duration") or None,
        "match_key": match_key(artist_name, track["title"]),
        "library_track_id": library_id,
        "library_format": None if library_id is None else library.formats[library_id],
        "request": _request(request),
    }


async def deezer_preview(deezer_id: int) -> str | None:
    """Deezer's 30-second clip of a Deezer track, looked up now; None when it has none. Raises
    `DeezerUnreachable`."""
    try:
        with http.user_waiting():
            track = await deezer.get_track(deezer_id)
    except Exception as exc:
        logger.warning("Deezer track lookup failed: %s", http.describe_error(exc))
        raise DeezerUnreachable from exc
    return track.get("preview") or None


class NotPickable(Exception):
    """A picked track is already In Library; the message is for the user."""


async def request_downloads(
    session: AsyncSession, queue: JobQueue, deezer_ids: list[int], album: str | None = None
) -> list[dict]:
    """One Discovery Download request per picked Deezer track (one already on its way for the
    same song is kept), made from what Deezer says the track is, not from what the page showed:
    its artist, title, length and album (`album` instead, when the album page names it). No
    recording MBID. Returns the picked tracks as rows, with their request. Raises
    `DeezerUnreachable` (nothing is requested then), `NotPickable` when one is In Library."""
    ids = list(dict.fromkeys(deezer_ids))
    try:
        with http.user_waiting():
            tracks = await asyncio.gather(*(deezer.get_track(i) for i in ids))
    except Exception as exc:
        logger.warning("Deezer track lookup failed: %s", http.describe_error(exc))
        raise DeezerUnreachable from exc
    library = await library_index(session)
    if any(_in_library(library, t) for t in tracks):
        raise NotPickable("This track is already in the Library.")
    for track in tracks:
        await download_requests.request_discovery(
            session,
            queue,
            artist=_artist(track).get("name") or "",
            title=track["title"],
            album=album if album is not None else (track.get("album") or {}).get("title"),
            duration=track.get("duration") or None,
            recording_id=None,
        )
    return await _rows(session, list(tracks))


def _in_library(library: LibraryIndex, track: dict) -> bool:
    return library.match(None, _artist(track).get("name") or "", track["title"]) is not None
