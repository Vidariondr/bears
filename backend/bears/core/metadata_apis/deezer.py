from bears.core import http

DEEZER_BASE_URL = "https://api.deezer.com"
_TRACKS_PAGE = 200  # Deezer's default page is 25 tracks; 200 gets nearly every album at once
_ALBUMS_PAGE = 100  # Deezer's default page is 25 releases; 100 gets most discographies at once


class DeezerError(Exception):
    """Deezer answers errors (an unknown id, a quota) with HTTP 200 and an `error` object."""


def _checked(body: dict) -> dict:
    error = body.get("error") if isinstance(body, dict) else None
    if error:
        message = error.get("message") if isinstance(error, dict) else None
        raise DeezerError(message or str(error))
    return body


async def get_playlist(playlist_id: str) -> dict:
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/playlist/{playlist_id}")
        response.raise_for_status()
        return response.json()


async def get_album(album_id: str) -> dict:
    """An album's title, `release_date`, `record_type`, `nb_tracks`, `artist`, `cover_*`, and
    `tracks.data` in album order (those may stop short of `nb_tracks` and lack ISRCs, track
    and disc numbers: use `get_album_tracks` for those)."""
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/album/{album_id}")
        response.raise_for_status()
        return _checked(response.json())


async def get_album_tracks(album_id: str) -> list[dict]:
    """Every track of an album (`disk_number`, `track_position`, `title`, `duration` in seconds,
    `isrc`, `id`), following Deezer's pages."""
    tracks: list[dict] = []
    async with http.client("deezer") as client:
        url: str | None = f"{DEEZER_BASE_URL}/album/{album_id}/tracks"
        params: dict | None = {"limit": _TRACKS_PAGE}
        while url:
            response = await client.get(url, params=params)
            response.raise_for_status()
            body = _checked(response.json())
            tracks += body.get("data") or []
            url, params = body.get("next"), None  # `next` carries its own query
    return tracks


async def search_album(query: str) -> dict:
    """Deezer's first page of albums for `query` (`data`; raises `DeezerError` on an error body)."""
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/search/album", params={"q": query})
        response.raise_for_status()
        return _checked(response.json())


async def search_track(query: str) -> dict:
    """Deezer's first page of tracks for `query` (`data`; raises `DeezerError` on an error body)."""
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/search/track", params={"q": query})
        response.raise_for_status()
        return _checked(response.json())


async def get_track(track_id: int) -> dict:
    """One track by Deezer id: `title`, `duration`, `preview` (a signed URL that expires; "" when
    none), `artist`, `album`."""
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/track/{track_id}")
        response.raise_for_status()
        return _checked(response.json())


async def search_artist(query: str) -> dict:
    """Deezer's first page of artists for `query` (`data`: `id`, `name`, `picture_*`; ranked
    loosely, so other artists come too; raises `DeezerError` on an error body)."""
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/search/artist", params={"q": query})
        response.raise_for_status()
        return _checked(response.json())


async def get_artist(artist_id: int) -> dict:
    """One artist by Deezer id: `name`, `picture_*`, `nb_album`."""
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/artist/{artist_id}")
        response.raise_for_status()
        return _checked(response.json())


async def get_artist_top(artist_id: int, limit: int = 10) -> dict:
    """An artist's most played tracks (`data`, shaped like search's tracks but without `isrc`)."""
    async with http.client("deezer") as client:
        response = await client.get(
            f"{DEEZER_BASE_URL}/artist/{artist_id}/top", params={"limit": limit}
        )
        response.raise_for_status()
        return _checked(response.json())


async def get_artist_albums(artist_id: int) -> list[dict]:
    """Every release of an artist (`id`, `title`, `record_type`: album / ep / single / compile,
    `release_date`, `cover_*`; no `artist`), in Deezer's order, following its pages."""
    releases: list[dict] = []
    async with http.client("deezer") as client:
        url: str | None = f"{DEEZER_BASE_URL}/artist/{artist_id}/albums"
        params: dict | None = {"limit": _ALBUMS_PAGE}
        while url:
            response = await client.get(url, params=params)
            response.raise_for_status()
            body = _checked(response.json())
            releases += body.get("data") or []
            url, params = body.get("next"), None  # `next` carries its own query
    return releases
