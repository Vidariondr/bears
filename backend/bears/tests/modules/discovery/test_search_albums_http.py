"""Albums in Search: the results' Albums group (cards marked In Library when the Library has an
album of the same album artist + title, no per-album Deezer call) and the album page (Deezer's
tracklist in album order as track rows; the browser counts "N of M in Library" from them)."""

import httpx
import pytest

from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import add_album_to_library, add_to_library
from bears.tests.modules.discovery.test_search_http import deezer_search, deezer_track, search


def deezer_album(deezer_id, title, artist, *, record_type="album"):
    """One album as Deezer's album search lists it (`fixtures/http/deezer/search_album.json`)."""
    return {
        "id": deezer_id,
        "title": title,
        "cover_medium": f"https://cdn/{deezer_id}.jpg",
        "record_type": record_type,
        "nb_tracks": 2,
        "artist": {"id": 7, "name": artist},
    }


def album_page_reply(album: dict, *, pages: dict[str, list[dict]] | None = None):
    """A Deezer answering `GET /album/{id}` with `album` and `GET /track/{id}` with its tracks;
    `pages` answers `/album/{id}/tracks` (and its `next` pages) by URL."""
    tracks = {t["id"]: t for t in album["tracks"]["data"]}
    for page in (pages or {}).values():
        tracks |= {t["id"]: t for t in page}

    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.deezer.com"
        path = request.url.path
        if path == f"/album/{album['id']}":
            return httpx.Response(200, json=album)
        if path.startswith("/track/"):
            return httpx.Response(200, json=tracks[int(path.rsplit("/", 1)[1])])
        if pages is not None and path == f"/album/{album['id']}/tracks":
            index = int(request.url.params.get("index", 0))
            keys = sorted(pages)
            data = pages[keys[0] if index == 0 else keys[1]]
            body: dict = {"data": data, "total": sum(len(p) for p in pages.values())}
            if index == 0 and len(keys) > 1:
                body["next"] = f"https://api.deezer.com/album/{album['id']}/tracks?index=200"
            return httpx.Response(200, json=body)
        return httpx.Response(200, json={"error": {"code": 800, "message": "no data"}})

    return reply


def small_album(*tracks, nb_tracks=None) -> dict:
    return {
        "id": 55,
        "title": "Small Album",
        "cover_medium": "https://cdn/55.jpg",
        "record_type": "ep",
        "release_date": "2001-05-01",
        "nb_tracks": len(tracks) if nb_tracks is None else nb_tracks,
        "artist": {"id": 7, "name": "Artist"},
        "tracks": {"data": list(tracks)},
    }


async def album_page(client, deezer_id) -> httpx.Response:
    return await client.get(f"/api/discovery/albums/{deezer_id}")


# --- Albums group ------------------------------------------------------------------------------


async def test_search_shows_deezers_albums_as_cards(client, http_wire):
    http_wire.respond(
        lambda request: httpx.Response(
            200,
            json=recorded("deezer/search_album")
            if request.url.path == "/search/album"
            else {"data": []},
        )
    )

    body = (await search(client, "Pixies Doolittle")).json()

    first = body["albums"][0]
    assert first == {
        "deezer_id": 106387,
        "title": "Doolittle",
        "artist": {"id": 652, "name": "Pixies"},
        "cover": first["cover"],
        "record_type": "album",
        "in_library": False,
    }
    assert first["cover"].startswith("https://")
    assert len(body["albums"]) == 3
    assert body["tracks"] == []


async def test_an_album_card_is_in_library_by_album_artist_and_title(
    client, http_wire, session_maker
):
    await add_album_to_library(session_maker, "Doolittle", "Pixies")
    http_wire.respond(
        deezer_search(
            albums=[
                # Normalised as track matching is: case, width, spacing.
                deezer_album(1, "  ＤＯＯＬＩＴＴＬＥ ", "pixies"),
                # Near-misses (the accepted gap: another edition's title isn't marked).
                deezer_album(2, "Doolittle (Remastered)", "Pixies"),
                deezer_album(3, "Doolittle", "Another Artist"),
            ]
        )
    )

    albums = (await search(client, "doolittle")).json()["albums"]

    assert [a["in_library"] for a in albums] == [True, False, False]


async def test_deezer_failing_on_the_album_search_fails_the_whole_search(client, http_wire):
    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/album":
            return httpx.Response(200, json={"error": {"message": "Quota limit exceeded"}})
        return httpx.Response(200, json={"data": [deezer_track(1, "Song", "Artist")]})

    http_wire.respond(reply)

    response = await search(client, "song")

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't reach Deezer"


# --- Album page --------------------------------------------------------------------------------


async def test_the_album_page_lists_deezers_tracks_in_album_order(client, http_wire):
    http_wire.respond(recorded("deezer/album"))

    response = await album_page(client, 106387)

    assert response.status_code == 200
    assert [r.url.path for r in http_wire.requests] == ["/album/106387"]
    body = response.json()
    assert {k: v for k, v in body.items() if k not in ("tracks", "cover")} == {
        "deezer_id": 106387,
        "title": "Doolittle",
        "artist": {"id": 652, "name": "Pixies"},
        "record_type": "album",
        "year": 1989,
        "downloads_available": False,
    }
    assert body["cover"].startswith("https://")
    assert len(body["tracks"]) == 15
    first = body["tracks"][0]
    assert (first["deezer_id"], first["title"], first["duration"]) == (945378, "Debaser", 171)
    assert first["album"]["id"] == 106387
    assert first["album"]["title"] == "Doolittle"
    assert first["library_track_id"] is None


async def test_album_page_rows_are_marked_in_library(client, http_wire, session_maker):
    song = await add_to_library(session_maker, "Song B", "Artist", fmt="flac")
    http_wire.respond(
        album_page_reply(
            small_album(deezer_track(1, "Song A", "Artist"), deezer_track(2, "Song B", "Artist"))
        )
    )

    tracks = (await album_page(client, 55)).json()["tracks"]

    assert [t["library_track_id"] for t in tracks] == [None, song]


async def test_album_page_counts_tracks_whose_files_credit_several_artists(
    client, http_wire, session_maker
):
    """Deezer credits the main artist ("Avicii"); the Library files credit every one."""
    lonely = await add_to_library(session_maker, "Lonely Together", "Avicii; Rita Ora")
    friend = await add_to_library(
        session_maker, "Friend of Mine", "Vargas & Lagola", artists=["Avicii", "Vargas", "Lagola"]
    )
    bad = await add_to_library(session_maker, "Bad Reputation", "Avicii feat. Joe Janiak")
    await add_to_library(session_maker, "Without You", "Rita Ora; Sandro Cavazza")
    http_wire.respond(
        album_page_reply(
            small_album(
                deezer_track(1, "Friend Of Mine", "Avicii"),
                deezer_track(2, "Lonely Together", "Avicii"),
                deezer_track(3, "Bad Reputation", "Avicii"),
                deezer_track(4, "Without You", "Avicii"),
                deezer_track(5, "So Much Better (Avicii Remix)", "Avicii"),
            )
        )
    )

    tracks = (await album_page(client, 55)).json()["tracks"]

    assert [t["library_track_id"] for t in tracks] == [friend, lonely, bad, None, None]


async def test_tracks_without_their_album_get_the_pages_album(client, http_wire):
    bare = deezer_track(1, "Song A", "Artist")
    del bare["album"]
    http_wire.respond(album_page_reply(small_album(bare)))

    [track] = (await album_page(client, 55)).json()["tracks"]

    assert track["album"] == {"id": 55, "title": "Small Album", "cover": "https://cdn/55.jpg"}


async def test_an_album_longer_than_the_embedded_tracks_reads_every_page(client, http_wire):
    # Deezer's embedded tracks may stop short of a long album: the whole tracklist is paged.
    embedded = [deezer_track(i, f"Song {i}", "Artist") for i in range(1, 3)]
    first_page = [deezer_track(i, f"Song {i}", "Artist") for i in range(1, 4)]
    second_page = [deezer_track(4, "Song 4", "Artist")]
    http_wire.respond(
        album_page_reply(
            small_album(*embedded, nb_tracks=4), pages={"1": first_page, "2": second_page}
        )
    )

    tracks = (await album_page(client, 55)).json()["tracks"]

    assert [t["title"] for t in tracks] == ["Song 1", "Song 2", "Song 3", "Song 4"]


@pytest.mark.parametrize(
    "reply",
    [
        lambda request: httpx.Response(503),
        lambda request: httpx.Response(200, json={"error": {"code": 800, "message": "no data"}}),
    ],
    ids=["http error", "error body"],
)
async def test_deezer_failing_on_the_album_page_is_502(client, http_wire, reply):
    http_wire.respond(reply)

    response = await album_page(client, 55)

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't reach Deezer"


async def test_the_album_page_says_whether_tracks_can_be_downloaded(client, http_wire, downloader):
    http_wire.respond(album_page_reply(small_album(deezer_track(1, "Song A", "Artist"))))

    assert (await album_page(client, 55)).json()["downloads_available"] is True
