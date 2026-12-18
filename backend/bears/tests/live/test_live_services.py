"""Opt-in: `uv run pytest -m live`. Calls each real service once, through Bears' own clients,
with the request its recording came from (`fixtures/http/*/README.md`), and checks the reply
still has every field Bears reads (`service_shapes.SHAPES`). Never in the pre-commit hook (rate
limits, flakiness, offline commits). A test skips without network or without the key it needs."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from bears.config import settings
from bears.core.covers import download_cover
from bears.core.metadata_apis import acoustid, coverartarchive, deezer, itunes, musicbrainz
from bears.tests.http_wire import recorded
from bears.tests.service_shapes import SHAPES, missing_fields

pytestmark = pytest.mark.live

_last_musicbrainz_call = 0.0


async def _spaced_for_musicbrainz(call: Awaitable[dict]) -> dict:
    # MusicBrainz allows about one request a second.
    global _last_musicbrainz_call
    wait = _last_musicbrainz_call + 1.1 - time.monotonic()
    if wait > 0:
        await asyncio.sleep(wait)
    try:
        return await call
    finally:
        _last_musicbrainz_call = time.monotonic()


def _acoustid_lookup() -> Awaitable[dict]:
    if not settings.acoustid_api_key:
        pytest.skip("no AcoustID key (ACOUSTID_API_KEY in .env)")
    request = recorded("acoustid/lookup_request")
    return acoustid.lookup_fingerprint(request["fingerprint"], request["duration"])


CALLS: dict[str, Callable[[], Awaitable[dict]]] = {
    "itunes/search_song": lambda: itunes.search("Pixies Wave of Mutilation"),
    "itunes/search_album": lambda: itunes.search("Pixies Doolittle", "album"),
    "deezer/search_track": lambda: deezer.search_track("Pixies Wave of Mutilation"),
    "deezer/search_album": lambda: deezer.search_album("Pixies Doolittle"),
    "musicbrainz/search_recordings": lambda: _spaced_for_musicbrainz(
        musicbrainz.search_recordings("Pixies Wave of Mutilation", 10)
    ),
    "musicbrainz/search_releases": lambda: _spaced_for_musicbrainz(
        musicbrainz.search_releases("Pixies Doolittle", 24)
    ),
    "musicbrainz/lookup_recording": lambda: _spaced_for_musicbrainz(
        musicbrainz.lookup_recording("30f3f33e-8d0c-4e69-8539-cbd701d18f28")
    ),
    "acoustid/lookup": _acoustid_lookup,
}


async def _online(make_call: Callable[[], Awaitable[Any]]) -> Any:
    for attempt in (1, 2):
        try:
            return await make_call()
        except httpx.TransportError as exc:
            pytest.skip(f"no network: {type(exc).__name__}")
        except httpx.HTTPStatusError as exc:
            # Rate limited or briefly down says nothing about the reply's shape (MusicBrainz
            # answers 503 when busy; issue 16): one more try after a pause, then skip.
            if exc.response.status_code not in (429, 503):
                raise
            if attempt == 2:
                pytest.skip(f"{exc.request.url.host} busy: {exc.response.status_code}")
            await asyncio.sleep(3)


def test_every_recording_has_a_live_call():
    assert sorted(CALLS) == sorted(SHAPES)


@pytest.mark.parametrize("name", sorted(CALLS))
async def test_service_still_sends_what_bears_reads(name):
    reply = await _online(CALLS[name])

    assert missing_fields(name, reply) == []


async def test_cover_art_archive_still_serves_a_front_cover():
    # Pixies, Doolittle (the release group in musicbrainz/search_releases.json).
    url = coverartarchive.release_group_front_cover_url("1aa41b19-5a72-341b-bd91-4cf61d1dab6b")
    try:
        image = await download_cover(url)
    except Exception as exc:
        cause = exc.__cause__
        if isinstance(cause, httpx.TransportError):
            pytest.skip(f"no network: {type(cause).__name__}")
        # Busy, as for the other services: not a sign the archive changed.
        if isinstance(cause, httpx.HTTPStatusError) and cause.response.status_code in (429, 503):
            pytest.skip(f"coverartarchive.org busy: {cause.response.status_code}")
        raise

    assert image.mime in ("image/jpeg", "image/png")
