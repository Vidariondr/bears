"""ListenBrainz (api.listenbrainz.org): the playlists it makes for a user. Public playlists need
no token, so Bears only knows the username.

A request that fails in a way that may pass on its own (a 5xx, a timeout or connection error,
or a 200 that isn't JSON: ListenBrainz sometimes answers with a "Verifying your browser" page)
is tried once more after `RETRY_PAUSE_S`. A 4xx (an unknown username) isn't."""

import asyncio
import logging

import httpx

from bears.core import http

logger = logging.getLogger(__name__)

LISTENBRAINZ_BASE_URL = "https://api.listenbrainz.org"
# The most a `createdfor` page holds; ListenBrainz keeps only a few editions of each series, so
# one page covers them.
_CREATED_FOR_COUNT = 100
RETRY_PAUSE_S = 2.0


class NotJson(Exception):
    """ListenBrainz answered 200 with something other than JSON (its bot check's HTML page)."""


def _json(response: httpx.Response) -> dict:
    try:
        return response.json()
    except ValueError:
        url = response.request.url
        kind = "HTML" if "html" in response.headers.get("Content-Type", "") else "a non-JSON reply"
        raise NotJson(f"{kind} instead of JSON from {url.host}{url.path}") from None


async def _get_once(url: str, params: dict | None) -> dict:
    async with http.client("listenbrainz") as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return _json(response)


def _may_pass(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError | NotJson)


async def _get(url: str, params: dict | None = None) -> dict:
    try:
        return await _get_once(url, params)
    except Exception as exc:
        if not _may_pass(exc):
            raise
        logger.info("ListenBrainz: %s; trying once more", http.describe_error(exc))
    await asyncio.sleep(RETRY_PAUSE_S)
    return await _get_once(url, params)


async def created_for(username: str) -> dict:
    """The playlists ListenBrainz made for `username`, newest first, each without its tracks:
    `{"playlists": [{"playlist": {"identifier", "title", "date", "extension"}}], ...}`."""
    return await _get(
        f"{LISTENBRAINZ_BASE_URL}/1/user/{username}/playlists/createdfor",
        {"count": _CREATED_FOR_COUNT},
    )


async def get_playlist(mbid: str) -> dict:
    """One playlist with its tracks: `{"playlist": {..., "track": [...]}}`."""
    return await _get(f"{LISTENBRAINZ_BASE_URL}/1/playlist/{mbid}")
