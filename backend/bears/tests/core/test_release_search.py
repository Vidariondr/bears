"""`bears.core.library.release_search` (Find Release, an Incoming album's Release search) and
`fetch_tracklist`, against recorded replies (`fixtures/http/`). The Library's HTTP tests
(`tests/modules/library/test_release_link_http.py`) cover ranking ties and a pasted link."""

import httpx

from bears.core.library import fetch_tracklist, release_search
from bears.tests.http_wire import recorded

SMOKE_AND_MIRRORS = "f50a6160-c97f-47cf-8546-5fd297df5ba3"


def _recorded_searches(request: httpx.Request) -> httpx.Response:
    if request.url.host == "musicbrainz.org":
        return httpx.Response(200, json=recorded("musicbrainz/search_releases_fielded"))
    return httpx.Response(200, json=recorded("deezer/search_album_fielded"))


async def test_both_sources_are_searched_by_album_artist_and_album(http_wire):
    http_wire.respond(_recorded_searches)

    outcome = await release_search.search("Imagine Dragons", "Smoke + Mirrors", 21, 2015)

    queries = {
        r.url.host: r.url.params.get("query") or r.url.params["q"] for r in http_wire.requests
    }
    assert queries == {
        "musicbrainz.org": 'artist:"Imagine Dragons" AND release:"Smoke + Mirrors"',
        "api.deezer.com": 'artist:"Imagine Dragons" album:"Smoke + Mirrors"',
    }
    assert outcome.failed == []
    # 21 files: the 21-track deluxe edition first, then the closest track counts; of the two
    # 13-track ones, the one dated 2015 (Deezer's search gives no date).
    ranked = [(r.source, r.title, r.track_count) for r in outcome.results]
    assert ranked == [
        ("deezer", "Smoke + Mirrors (Deluxe)", 21),
        ("musicbrainz", "Smoke + Mirrors", 20),
        ("musicbrainz", "Smoke + Mirrors", 17),
        ("musicbrainz", "Smoke + Mirrors", 13),
        ("deezer", "Smoke + Mirrors", 13),
    ]
    assert outcome.results[0].cover_url and outcome.results[0].cover_url.startswith("https://")


async def test_a_failing_source_is_named_and_the_other_still_answers(http_wire):
    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "musicbrainz.org":
            return httpx.Response(500)
        return _recorded_searches(request)

    http_wire.respond(reply)

    outcome = await release_search.search("Imagine Dragons", "Smoke + Mirrors", 13, None)

    assert outcome.failed == ["Couldn't search MusicBrainz."]
    assert {r.source for r in outcome.results} == {"deezer"}


async def test_a_musicbrainz_tracklist_keeps_the_album_artist_and_each_tracks_artists(http_wire):
    http_wire.respond(recorded("musicbrainz/lookup_release"))

    tracklist = await fetch_tracklist("musicbrainz", SMOKE_AND_MIRRORS)

    assert (tracklist.title, tracklist.artist, tracklist.artists) == (
        "Smoke + Mirrors",
        "Imagine Dragons",
        ("Imagine Dragons",),
    )
    assert len(tracklist.tracks) == 17
    first = tracklist.tracks[0]
    assert (first.disc, first.position, first.artists) == (1, 1, ("Imagine Dragons",))
    assert first.release_track_id and first.recording_id and first.length


async def test_a_deezer_tracklist_numbers_tracks_by_disc(http_wire):
    album = {"id": 11428620, "title": "Smoke + Mirrors (Deluxe)", "record_type": "album",
             "release_date": "2015-02-17", "artist": {"name": "Imagine Dragons"}}  # fmt: skip

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/tracks"):
            return httpx.Response(200, json=recorded("deezer/album_tracks"))
        return httpx.Response(200, json=album)

    http_wire.respond(reply)

    tracklist = await fetch_tracklist("deezer", "11428620")

    assert tracklist.artist == "Imagine Dragons"
    assert len(tracklist.tracks) == 21
    assert all(t.length for t in tracklist.tracks)
