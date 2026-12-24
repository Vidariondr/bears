"""Search: Discovery's box asks Deezer for tracks and marks each one In Library by normalised
artist + title only (Deezer gives no recording MBID). Nothing is stored: no history, no cache.
Deezer signs its preview URLs and they expire, so a row's clip is looked up by its Deezer track id
when the user presses play (`deezer_preview`)."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core import http
from bears.core.library import download_requests
from bears.core.library.same_track import match_key
from bears.core.metadata_apis import deezer
from bears.modules.discovery.in_library import LibraryIndex, library_index

logger = logging.getLogger(__name__)


class DeezerUnreachable(Exception):
    """Deezer couldn't be asked, or answered an error; trying again may work."""


async def search(session: AsyncSession, query: str) -> dict:
    """Deezer's tracks for `query`, in Deezer's order, as rows (`_row`). Raises
    `DeezerUnreachable`."""
    try:
        with http.user_waiting():
            body = await deezer.search_track(query)
    except Exception as exc:
        logger.warning("Deezer search failed: %s", http.describe_error(exc))
        raise DeezerUnreachable from exc
    found = [t for t in body.get("data") or [] if t.get("id") and t.get("title")]
    return {"query": query, "tracks": await _rows(session, found)}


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
