"""Each real cover search source, with only its HTTP reply faked: the JSON → cover mapping, with
the largest image each service offers.

The mapping tests answer through the real client functions with recorded real responses
(`tests/fixtures/http/`, via `http_wire`); hand-built replies remain only for what the recordings
don't show, and say so."""

import httpx
import pytest

from bears.config import settings
from bears.core.cover_search import (
    CoverArtArchiveCoverSearch,
    DeezerCoverSearch,
    DiscogsCoverSearch,
    ItunesCoverSearch,
    cover_search,
    default_cover_search_sources,
    set_cover_search_sources,
)
from bears.tests.http_wire import recorded


async def test_itunes_asks_for_albums_and_rewrites_artwork_to_1200px(http_wire):
    http_wire.respond(recorded("itunes/search_album"))

    results = await ItunesCoverSearch().search("Pixies Doolittle", 8)

    assert http_wire.request.url.params["entity"] == "album"
    assert [(r.source, r.artist, r.album) for r in results] == [
        ("itunes", "Pixies", "Doolittle"),
        ("itunes", "Pixies", "Doolittle 25: B-Sides, Peel Sessions and Demos"),
        ("itunes", "Pixies", "Doolittle"),
    ]
    assert results[0].url == (
        "https://is1-ssl.mzstatic.com/image/thumb/Music211/v4/34/07/72/"
        "34077276-8f67-c638-8c4f-73dd89d2dfab/5014436905025.png/1200x1200bb.jpg"
    )


async def test_itunes_skips_an_album_without_artwork():
    # Hand-built: every recorded album has artwork.
    async def _reply(term: str, entity: str) -> dict:
        return {"results": [{"collectionName": "No Artwork", "artistName": "Pixies"}]}

    assert await ItunesCoverSearch(fetch=_reply).search("Pixies", 8) == []


async def test_deezer_uses_the_xl_cover(http_wire):
    http_wire.respond(recorded("deezer/search_album"))

    results = await DeezerCoverSearch().search("Pixies Doolittle", 8)

    assert [(r.source, r.artist, r.album) for r in results] == [
        ("deezer", "Pixies", "Doolittle"),
        ("deezer", "Pixies", "Doolittle 25: B-Sides, Peel Sessions And Demos"),
        ("deezer", "Pixies", "Doolittle 25: B-Sides, Peel Sessions And Demos"),
    ]
    assert results[0].url == (
        "https://cdn-images.dzcdn.net/images/cover/4ca682e61a245cb93065a0e4ec61e404/"
        "1000x1000-000000-80-0-0.jpg"
    )


async def test_deezer_skips_an_album_without_a_cover():
    # Hand-built: every recorded album has a cover.
    async def _reply(query: str) -> dict:
        return {"data": [{"title": "Coverless", "artist": {"name": "Pixies"}}]}

    assert await DeezerCoverSearch(fetch=_reply).search("Pixies", 8) == []


async def test_cover_art_archive_gives_one_cover_per_release_group(http_wire):
    http_wire.respond(recorded("musicbrainz/search_releases"))

    results = await CoverArtArchiveCoverSearch().search("Pixies Doolittle", 8)

    # Extra releases asked for: several editions collapse into one cover.
    assert http_wire.request.url.params["limit"] == "24"
    # The two Pixies releases are editions of one release group.
    assert [(r.source, r.url, r.artist, r.album) for r in results] == [
        (
            "coverartarchive",
            "https://coverartarchive.org/release-group/2649726e-f617-4b50-a33d-fccb3cce17ab"
            "/front-1200",
            "Various Artists",
            "UnderCover Presents: 100+ San Francisco Bay Area Musicians Play a Tribute to"
            " Pixies' Doolittle",
        ),
        (
            "coverartarchive",
            "https://coverartarchive.org/release-group/1aa41b19-5a72-341b-bd91-4cf61d1dab6b"
            "/front-1200",
            "Pixies",
            "Doolittle",
        ),
    ]


async def test_cover_art_archive_falls_back_to_the_release_cover_without_a_group():
    # Hand-built: MusicBrainz always sends a release group; Bears copes if it doesn't.
    async def _reply(query: str, limit: int) -> dict:
        return {"releases": [{"id": "rel-surfer", "title": "Surfer Rosa", "artist-credit": []}]}

    results = await CoverArtArchiveCoverSearch(fetch=_reply).search("Pixies", 8)

    assert [(r.url, r.artist, r.album) for r in results] == [
        ("https://coverartarchive.org/release/rel-surfer/front-1200", None, "Surfer Rosa")
    ]


async def test_results_are_capped_at_the_limit(http_wire):
    http_wire.respond(recorded("deezer/search_album"))

    results = await DeezerCoverSearch().search("Pixies Doolittle", 2)

    assert [r.album for r in results] == [
        "Doolittle",
        "Doolittle 25: B-Sides, Peel Sessions And Demos",
    ]


async def test_a_timed_out_source_is_logged_by_its_error_type(http_wire, caplog):
    # httpx timeouts have an empty message, which used to leave a blank log line.
    def _time_out(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("", request=request)

    http_wire.respond(_time_out)
    set_cover_search_sources((CoverArtArchiveCoverSearch(),))

    answer = await cover_search("Nine Inch Nails The Slip")

    assert answer.failed == ["Cover Art Archive"]
    assert "Cover Art Archive cover search failed: ReadTimeout" in caplog.text


# --- Discogs (only with a token) ------------------------------------------------------------


@pytest.fixture
def discogs_token(monkeypatch):
    monkeypatch.setattr(settings, "discogs_token", "tok-123")


async def test_discogs_gives_a_cover_per_result_with_an_image(http_wire, discogs_token):
    http_wire.respond(recorded("discogs/search_releases"))

    results = await DiscogsCoverSearch().search("Defiance Demo 1987", 8)

    # One request, for twice the limit: results without an image are skipped.
    assert http_wire.request.url.params["per_page"] == "16"
    # The second recorded result has only the placeholder image; the artist's "(10)" is
    # Discogs' disambiguation number, not part of the name.
    assert [(r.source, r.artist, r.album) for r in results] == [
        ("discogs", "Defiance", "Checkmate: The Demo Collection"),
        ("discogs", "Sacrifice", "Forward To Termination"),
    ]
    assert results[0].url == (
        "https://i.discogs.com/7iKTbvff8oQFUqpiwU-0lidk7pte5ekF1EkQuNzlZsk/rs:fit/g:sm/q:90/"
        "h:617/w:600/czM6Ly9kaXNjb2dz/LWRhdGFiYXNlLWlt/YWdlcy9SLTE2MjI4/ODI4LTE2ODA4Njc5/"
        "MDYtMjM0OC5qcGVn.jpeg"
    )
    # Each Discogs cover links to its release's page on discogs.com, for the attribution.
    assert [r.page_url for r in results] == [
        "https://www.discogs.com/release/16228828-Defiance-Checkmate-The-Demo-Collection",
        "https://www.discogs.com/release/5277656-Sacrifice-Forward-To-Termination",
    ]


async def test_discogs_skips_a_result_without_any_image():
    # Hand-built: in the recording an image-less result carries the placeholder instead.
    async def _reply(query: str, per_page: int) -> dict:
        return {"results": [{"title": "Pixies - Doolittle", "cover_image": "", "thumb": ""}]}

    assert await DiscogsCoverSearch(fetch=_reply).search("Pixies", 8) == []


def test_without_a_token_discogs_is_not_a_source(monkeypatch):
    monkeypatch.setattr(settings, "discogs_token", "")

    assert [s.name for s in default_cover_search_sources()] == [
        "iTunes",
        "Deezer",
        "Cover Art Archive",
    ]


def test_with_a_token_discogs_is_a_source(discogs_token):
    assert "Discogs" in [s.name for s in default_cover_search_sources()]


@pytest.mark.parametrize("status", [401, 429])
async def test_a_discogs_error_names_discogs_as_failed_and_keeps_the_others(
    http_wire, discogs_token, status
):
    def _reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.discogs.com":
            return httpx.Response(status, json={"message": "nope"})
        return httpx.Response(200, json=recorded("deezer/search_album"))

    http_wire.respond(_reply)
    set_cover_search_sources((DeezerCoverSearch(), DiscogsCoverSearch()))

    answer = await cover_search("Pixies Doolittle")

    assert answer.failed == ["Discogs"]
    assert {r.source for r in answer.results} == {"deezer"}
