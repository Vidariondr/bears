"""ListenBrainz (api.listenbrainz.org): the playlists it makes for a user. Public playlists need
no token, so Bears only knows the username."""

from bears.core import http

LISTENBRAINZ_BASE_URL = "https://api.listenbrainz.org"
# The most a `createdfor` page holds; ListenBrainz keeps only a few editions of each series, so
# one page covers them.
_CREATED_FOR_COUNT = 100


async def created_for(username: str) -> dict:
    """The playlists ListenBrainz made for `username`, newest first, each without its tracks:
    `{"playlists": [{"playlist": {"identifier", "title", "date", "extension"}}], ...}`."""
    async with http.client("listenbrainz") as client:
        response = await client.get(
            f"{LISTENBRAINZ_BASE_URL}/1/user/{username}/playlists/createdfor",
            params={"count": _CREATED_FOR_COUNT},
        )
        response.raise_for_status()
        return response.json()


async def get_playlist(mbid: str) -> dict:
    """One playlist with its tracks: `{"playlist": {..., "track": [...]}}`."""
    async with http.client("listenbrainz") as client:
        response = await client.get(f"{LISTENBRAINZ_BASE_URL}/1/playlist/{mbid}")
        response.raise_for_status()
        return response.json()
