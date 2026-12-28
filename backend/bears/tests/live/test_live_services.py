"""Opt-in: `uv run pytest -m live`. Calls each real service once, through Bears' own clients,
with the request its recording came from (`fixtures/http/*/README.md`), and checks the reply
still has every field Bears reads (`service_shapes.SHAPES`). Never in the pre-commit hook (rate
limits, flakiness, offline commits). A test skips without network or without the key it needs."""

from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from bears.config import settings
from bears.core.covers import download_cover
from bears.core.library import release_search
from bears.core.metadata_apis import (
    acoustid,
    coverartarchive,
    deezer,
    discogs,
    itunes,
    listenbrainz,
    musicbrainz,
)
from bears.tests.http_wire import recorded
from bears.tests.service_shapes import SHAPES, missing_fields

pytestmark = pytest.mark.live


def _acoustid_lookup() -> Awaitable[dict]:
    if not settings.acoustid_user_key:
        pytest.skip("no AcoustID user key (BEARS_ACOUSTID_USER_KEY in .env)")
    request = recorded("acoustid/lookup_request")
    return acoustid.lookup_fingerprint(request["fingerprint"], request["duration"])


def _discogs_search() -> Awaitable[dict]:
    if not settings.discogs_token:
        pytest.skip("no Discogs token (BEARS_DISCOGS_TOKEN in .env)")
    return discogs.search_releases("Defiance Demo 1987", 16)


async def _listenbrainz_playlist() -> dict:
    # The recorded playlist expires two weeks after it was made: fetch one ListenBrainz still
    # lists for the same user.
    listed = await listenbrainz.created_for("rob")
    identifier = listed["playlists"][0]["playlist"]["identifier"]
    return await listenbrainz.get_playlist(identifier.rsplit("/", 1)[1])


async def _deezer_artist_albums() -> dict:
    # Bears reads every page at once; the recording is the first page, with its `next`.
    releases = await deezer.get_artist_albums(652)
    assert len(releases) > 25, "Pixies' discography spans more than Deezer's default page"
    return {"data": releases}


async def _deezer_album_tracks() -> dict:
    # Bears reads every page at once; the recording is all of them as one list.
    return {"data": await deezer.get_album_tracks("11428620")}


CALLS: dict[str, Callable[[], Awaitable[dict]]] = {
    "itunes/search_song": lambda: itunes.search("Pixies Wave of Mutilation"),
    "itunes/search_album": lambda: itunes.search("Pixies Doolittle", "album"),
    "deezer/search_track": lambda: deezer.search_track("Pixies Wave of Mutilation"),
    "deezer/search_album": lambda: deezer.search_album("Pixies Doolittle"),
    "deezer/track": lambda: deezer.get_track(945382),
    "deezer/album": lambda: deezer.get_album("106387"),
    "deezer/search_album_fielded": lambda: deezer.search_album(
        release_search.deezer_query("Imagine Dragons", "Smoke + Mirrors")
    ),
    "deezer/album_tracks": _deezer_album_tracks,
    "deezer/search_artist": lambda: deezer.search_artist("Pixies"),
    "deezer/artist": lambda: deezer.get_artist(652),
    "deezer/artist_top": lambda: deezer.get_artist_top(652, limit=10),
    "deezer/artist_albums": _deezer_artist_albums,
    "musicbrainz/search_recordings": lambda: musicbrainz.search_recordings(
        "Pixies Wave of Mutilation", 10
    ),
    "musicbrainz/search_recordings_nin": lambda: musicbrainz.search_recordings(
        "Nine Inch Nails 999,999", 10
    ),
    "musicbrainz/search_releases": lambda: musicbrainz.search_releases("Pixies Doolittle", 24),
    "musicbrainz/search_releases_fielded": lambda: musicbrainz.search_releases(
        release_search.musicbrainz_query("Imagine Dragons", "Smoke + Mirrors"), 25
    ),
    "musicbrainz/lookup_release": lambda: musicbrainz.lookup_release(
        "f50a6160-c97f-47cf-8546-5fd297df5ba3"
    ),
    "musicbrainz/lookup_recording": lambda: musicbrainz.lookup_recording(
        "30f3f33e-8d0c-4e69-8539-cbd701d18f28"
    ),
    "musicbrainz/lookup_recording_e": lambda: musicbrainz.lookup_recording(
        "5b9b9d94-82df-44c7-bfa9-9e02ee0905ca"
    ),
    "listenbrainz/createdfor": lambda: listenbrainz.created_for("rob"),
    "listenbrainz/playlist": _listenbrainz_playlist,
    "acoustid/lookup": _acoustid_lookup,
    "discogs/search_releases": _discogs_search,
}


async def _online(make_call: Callable[[], Awaitable[Any]]) -> Any:
    try:
        return await make_call()
    except httpx.TransportError as exc:
        pytest.skip(f"no network: {type(exc).__name__}")
    except httpx.HTTPStatusError as exc:
        # Rate limited or briefly down says nothing about the reply's shape (MusicBrainz
        # answers 503 when busy). `bears.core.http` already paces calls and retried once.
        if exc.response.status_code not in (429, 503):
            raise
        pytest.skip(f"{exc.request.url.host} busy: {exc.response.status_code}")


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


async def test_the_covers_service_downloads_a_discogs_cover():
    # Cover search hands the bare image URL (no token) to the browser and to the covers service.
    reply = await _online(_discogs_search)
    url = next(r["cover_image"] for r in reply["results"] if "spacer.gif" not in r["cover_image"])
    try:
        image = await download_cover(url)
    except Exception as exc:
        if isinstance(exc.__cause__, httpx.TransportError):
            pytest.skip(f"no network: {type(exc.__cause__).__name__}")
        raise

    assert image.mime in ("image/jpeg", "image/png")
