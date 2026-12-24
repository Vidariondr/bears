"""Search: Discovery's box searches Deezer (through the backend, never the browser) and shows the
Tracks it found, each marked In Library by artist + title, each playable: its Library file when
the Library has it, else Deezer's 30-second clip looked up by Deezer track id at play time."""

import httpx
import pytest

from bears.core.library import LibraryTrack, register_file
from bears.core.library import scan as scan_module
from bears.core.tags import TrackTags, write_tags
from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import add_to_library


@pytest.fixture
def music(tmp_path, monkeypatch, session_maker):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(scan_module, "async_session", session_maker)
    return root


def deezer_track(deezer_id, title, artist, *, duration=200):
    """One Deezer track, shaped like `fixtures/http/deezer/search_track.json`."""
    return {
        "id": deezer_id,
        "title": title,
        "duration": duration,
        "preview": f"https://cdnt-preview.dzcdn.net/{deezer_id}.mp3",
        "artist": {"id": 7, "name": artist},
        "album": {"id": 9, "title": "An Album", "cover_medium": "https://cdn/9.jpg"},
    }


def deezer_search(*tracks, albums=(), artists=()):
    """A Deezer whose track, album and artist searches answer `tracks`, `albums`, `artists`;
    anything else is a test failure."""

    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.deezer.com"
        found = {
            "/search/track": list(tracks),
            "/search/album": list(albums),
            "/search/artist": list(artists),
        }[request.url.path]
        return httpx.Response(200, json={"data": found, "total": len(found)})

    return reply


async def search(client, q) -> httpx.Response:
    return await client.get("/api/discovery/search", params={"q": q})


# --- Tracks ------------------------------------------------------------------------------------


async def test_search_shows_deezers_tracks_with_what_a_row_needs(client, http_wire):
    http_wire.respond(
        lambda request: httpx.Response(
            200,
            json=recorded("deezer/search_track")
            if request.url.path == "/search/track"
            else {"data": [], "total": 0},
        )
    )

    response = await search(client, "Pixies Wave of Mutilation")

    assert response.status_code == 200
    assert {r.url.params["q"] for r in http_wire.requests} == {"Pixies Wave of Mutilation"}
    body = response.json()
    assert body["query"] == "Pixies Wave of Mutilation"
    first = body["tracks"][0]
    assert first == {
        "deezer_id": 945382,
        "title": "Wave of Mutilation",
        "artist": {"id": 652, "name": "Pixies"},
        "album": {
            "id": 106387,
            "title": "Doolittle",
            "cover": first["album"]["cover"],
        },
        "duration": 123,
        "match_key": "pixies\nwave of mutilation",
        "library_track_id": None,
        "library_format": None,
        "request": None,
    }
    assert first["album"]["cover"].startswith("https://")
    assert len(body["tracks"]) == 3


async def test_in_library_is_by_artist_and_title_only(client, http_wire, session_maker):
    # The Library file's recording MBID doesn't matter: Deezer gives none.
    song = await add_to_library(session_maker, "Song", "Artist", mbid="4b8ac19a", fmt="flac")
    http_wire.respond(
        deezer_search(
            # Normalised: case, width, spacing.
            deezer_track(1, "  ＳＯＮＧ ", "artist"),
            # Near-misses that must not match.
            deezer_track(2, "Song (Live)", "Artist"),
            deezer_track(3, "Song (Remix)", "Artist"),
            deezer_track(4, "Song", "Another Artist"),
        )
    )

    tracks = (await search(client, "song")).json()["tracks"]

    assert [t["library_track_id"] for t in tracks] == [song, None, None, None]
    assert [t["library_format"] for t in tracks] == ["flac", None, None, None]


async def test_no_hits_is_an_empty_list(client, http_wire):
    http_wire.respond(deezer_search())

    response = await search(client, "zzzxq")

    assert response.status_code == 200
    assert response.json()["tracks"] == []


def _unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("down", request=request)


@pytest.mark.parametrize(
    "reply",
    [
        lambda request: httpx.Response(503),
        # Deezer answers its errors as HTTP 200 with an `error` object.
        lambda request: httpx.Response(200, json={"error": {"message": "Quota limit exceeded"}}),
        _unreachable,
    ],
    ids=["http error", "error body", "unreachable"],
)
async def test_deezer_failing_is_couldnt_reach_deezer(client, http_wire, reply):
    http_wire.respond(reply)

    response = await search(client, "pixies")

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't reach Deezer"


async def test_an_empty_query_is_refused_without_asking_deezer(client, http_wire):
    response = await search(client, "   ")

    assert response.status_code == 422
    assert http_wire.requests == []


async def test_search_says_whether_tracks_can_be_downloaded(client, http_wire, downloader):
    http_wire.respond(deezer_search())

    assert (await search(client, "x")).json()["downloads_available"] is True


async def test_searching_again_asks_deezer_again(client, http_wire):
    http_wire.respond(deezer_search(deezer_track(1, "Song", "Artist")))
    await search(client, "song")
    http_wire.requests.clear()

    await search(client, "song")

    # Nothing is stored: no cache (one search asks for artists, albums and tracks).
    assert sorted(r.url.path for r in http_wire.requests) == [
        "/search/album",
        "/search/artist",
        "/search/track",
    ]


# --- Preview -----------------------------------------------------------------------------------


async def test_a_rows_preview_is_deezers_clip_looked_up_by_its_deezer_id(client, http_wire):
    http_wire.respond(recorded("deezer/track"))

    response = await client.get("/api/discovery/deezer/tracks/945382/preview")

    assert response.status_code == 200
    assert http_wire.request.url.path == "/track/945382"
    assert response.json()["url"] == recorded("deezer/track")["preview"]


async def test_a_deezer_track_without_a_clip_has_no_preview(client, http_wire):
    http_wire.respond(deezer_track(5, "Song", "Artist") | {"preview": ""})

    response = await client.get("/api/discovery/deezer/tracks/5/preview")

    assert response.status_code == 404
    assert response.json()["detail"] == "No preview found"


async def test_deezer_failing_on_a_preview_is_502(client, http_wire):
    http_wire.respond({"error": {"type": "DataException", "message": "no data", "code": 800}})

    response = await client.get("/api/discovery/deezer/tracks/5/preview")

    assert response.status_code == 502


async def test_an_in_library_row_streams_its_library_file(client, music, audio_file):
    path = audio_file("mp3", dest=music / "Pixies" / "Debaser.mp3")
    write_tags(path, TrackTags(title="Debaser", artist="Pixies"))
    library_id = await register_file(path)

    whole = await client.get(f"/api/discovery/library/{library_id}/audio")
    part = await client.get(
        f"/api/discovery/library/{library_id}/audio", headers={"Range": "bytes=100-199"}
    )

    assert whole.status_code == 200
    assert whole.headers["content-type"] == "audio/mpeg"
    assert whole.content == path.read_bytes()
    assert part.status_code == 206


async def test_a_library_file_outside_the_music_folder_is_never_streamed(
    client, music, audio_file, session_maker, tmp_path
):
    path = audio_file("mp3", dest=music / "Debaser.mp3")
    write_tags(path, TrackTags(title="Debaser", artist="Pixies"))
    library_id = await register_file(path)
    outside = tmp_path / "secret.mp3"
    outside.write_bytes(b"not for you")
    async with session_maker() as session:
        (await session.get(LibraryTrack, library_id)).path = str(outside)
        await session.commit()

    assert (await client.get(f"/api/discovery/library/{library_id}/audio")).status_code == 404
    assert (await client.get("/api/discovery/library/999/audio")).status_code == 404
