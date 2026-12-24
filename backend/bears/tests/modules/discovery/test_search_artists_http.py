"""Artists in Search: the results' Artists group (pictures marked In Library when the Library has
that album artist) and the artist page (Deezer's top 10 as track rows, then the discography as
album cards, newest first, compilations left out)."""

import httpx
import pytest

from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import add_album_to_library, add_to_library
from bears.tests.modules.discovery.test_search_http import deezer_search, deezer_track, search


def deezer_artist(deezer_id, name):
    """One artist as Deezer's artist search lists it (`fixtures/http/deezer/search_artist.json`)."""
    return {
        "id": deezer_id,
        "name": name,
        "picture_medium": f"https://cdn/artist-{deezer_id}.jpg",
        "nb_album": 3,
    }


def release(deezer_id, title, record_type, release_date):
    """One release as Deezer's `/artist/{id}/albums` lists it (no `artist` field)."""
    return {
        "id": deezer_id,
        "title": title,
        "record_type": record_type,
        "release_date": release_date,
        "cover_medium": f"https://cdn/{deezer_id}.jpg",
    }


def artist_reply(artist: dict, top: list[dict], album_pages: list[list[dict]]):
    """A Deezer answering `/artist/{id}`, its `/top` and its `/albums`, the albums in
    `album_pages` linked by `next`; anything else is a test failure."""
    base = f"/artist/{artist['id']}"

    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.deezer.com"
        path = request.url.path
        if path == base:
            return httpx.Response(200, json=artist)
        if path == f"{base}/top":
            assert request.url.params["limit"] == "10"
            return httpx.Response(200, json={"data": top, "total": len(top)})
        assert path == f"{base}/albums", path
        page = int(request.url.params.get("index", 0))
        body: dict = {"data": album_pages[page], "total": sum(map(len, album_pages))}
        if page + 1 < len(album_pages):
            body["next"] = f"https://api.deezer.com{base}/albums?limit=100&index={page + 1}"
        return httpx.Response(200, json=body)

    return reply


async def artist_page(client, deezer_id) -> httpx.Response:
    return await client.get(f"/api/discovery/artists/{deezer_id}")


# --- Artists group -----------------------------------------------------------------------------


async def test_search_shows_deezers_artists_as_cards(client, http_wire):
    http_wire.respond(
        lambda request: httpx.Response(
            200,
            json=recorded("deezer/search_artist")
            if request.url.path == "/search/artist"
            else {"data": []},
        )
    )

    body = (await search(client, "Pixies")).json()

    first = body["artists"][0]
    assert first == {
        "deezer_id": 652,
        "name": "Pixies",
        "picture": first["picture"],
        "in_library": False,
    }
    assert first["picture"].startswith("https://")
    assert len(body["artists"]) == 3


async def test_an_artist_card_is_in_library_by_album_artist(client, http_wire, session_maker):
    await add_album_to_library(session_maker, "Doolittle", "Pixies")
    # A track artist alone isn't an album artist.
    await add_to_library(session_maker, "Song", "Frank Black")
    http_wire.respond(
        deezer_search(
            artists=[
                # Normalised as track matching is: case, width, spacing.
                deezer_artist(1, "  ＰＩＸＩＥＳ "),
                # Near-misses.
                deezer_artist(2, "The Pixies"),
                deezer_artist(3, "Pixies Tribute Band"),
                deezer_artist(4, "Frank Black"),
            ]
        )
    )

    artists = (await search(client, "pixies")).json()["artists"]

    assert [a["in_library"] for a in artists] == [True, False, False, False]


async def test_deezer_failing_on_the_artist_search_fails_the_whole_search(client, http_wire):
    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/artist":
            return httpx.Response(200, json={"error": {"message": "Quota limit exceeded"}})
        return httpx.Response(200, json={"data": [deezer_track(1, "Song", "Artist")]})

    http_wire.respond(reply)

    response = await search(client, "song")

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't reach Deezer"


# --- Artist page -------------------------------------------------------------------------------


async def test_the_artist_page_shows_the_artist_top_songs_and_discography(client, http_wire):
    # The recorded first page of albums has `next` set: the rest is on a second page.
    first_page = recorded("deezer/artist_albums")["data"]
    second_page = [release(9, "Come On Pilgrim", "ep", "1987-01-01")]
    http_wire.respond(
        artist_reply(
            recorded("deezer/artist"),
            recorded("deezer/artist_top")["data"],
            [first_page, second_page],
        )
    )

    response = await artist_page(client, 652)

    assert response.status_code == 200
    body = response.json()
    assert (body["deezer_id"], body["name"], body["in_library"]) == (652, "Pixies", False)
    assert body["picture"].startswith("https://")
    assert body["downloads_available"] is False
    top = body["top"][0]
    assert (top["title"], top["album"]["title"]) == ("Where Is My Mind?", "Death to the Pixies")
    assert len(body["top"]) == 3
    assert [(r["title"], r["year"]) for r in body["releases"]] == [
        ("Bossanova x Trompe Le Monde (Live)", 2025),
        ("The Night the Zombies Came", 2024),
        ("Pixies at the BBC, 1988-91", 2024),
        ("Come On Pilgrim", 1987),
    ]
    assert body["releases"][0] == {
        "deezer_id": 749605121,
        "title": "Bossanova x Trompe Le Monde (Live)",
        "artist": {"id": 652, "name": "Pixies"},
        "cover": body["releases"][0]["cover"],
        "record_type": "album",
        "in_library": False,
        "year": 2025,
    }


async def test_the_discography_is_newest_first_without_compilations(client, http_wire):
    http_wire.respond(
        artist_reply(
            deezer_artist(7, "Artist"),
            [],
            [
                [
                    release(1, "Old", "album", "1990-01-01"),
                    release(2, "Best Of", "compile", "2020-01-01"),
                    release(3, "Remaster", "album", "2026-03-01"),
                ],
                [release(4, "A Single", "single", "2001-06-01"), release(5, "Undated", "ep", "")],
            ],
        )
    )

    releases = (await artist_page(client, 7)).json()["releases"]

    assert [(r["title"], r["record_type"]) for r in releases] == [
        ("Remaster", "album"),
        ("A Single", "single"),
        ("Old", "album"),
        ("Undated", "ep"),
    ]


async def test_the_artist_and_their_albums_are_in_library_by_album_artist(
    client, http_wire, session_maker
):
    await add_album_to_library(session_maker, "Doolittle", "Pixies")
    song = await add_to_library(session_maker, "Debaser", "Pixies")
    http_wire.respond(
        artist_reply(
            deezer_artist(652, "Pixies"),
            [deezer_track(1, "Debaser", "Pixies"), deezer_track(2, "Gigantic", "Pixies")],
            [
                [
                    release(1, "Doolittle", "album", "1989-04-17"),
                    release(2, "Doolittle (Remastered)", "album", "2014-01-01"),
                ]
            ],
        )
    )

    body = (await artist_page(client, 652)).json()

    assert body["in_library"] is True
    assert [r["in_library"] for r in body["releases"]] == [False, True]
    assert [t["library_track_id"] for t in body["top"]] == [song, None]


@pytest.mark.parametrize(
    "reply",
    [
        lambda request: httpx.Response(503),
        lambda request: httpx.Response(200, json={"error": {"code": 800, "message": "no data"}}),
    ],
    ids=["http error", "error body"],
)
async def test_deezer_failing_on_the_artist_page_is_502(client, http_wire, reply):
    http_wire.respond(reply)

    response = await artist_page(client, 7)

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't reach Deezer"


async def test_the_artist_page_says_whether_tracks_can_be_downloaded(client, http_wire, downloader):
    http_wire.respond(artist_reply(deezer_artist(7, "Artist"), [], [[]]))

    assert (await artist_page(client, 7)).json()["downloads_available"] is True
