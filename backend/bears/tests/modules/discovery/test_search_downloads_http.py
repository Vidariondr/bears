"""Picking Search tracks to download: the browser sends Deezer track ids, the server reads each
track from Deezer by id and makes one Discovery Download request from Deezer's text (no recording
MBID), so a Playlist row of the same song shows the request too, and the other way round."""

import httpx

from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import (
    add_to_library,
    lb_track,
    page,
    run_jobs,
    store_playlist,
)
from bears.tests.modules.discovery.test_search_http import deezer_track


def deezer_tracks(*tracks):
    """A Deezer that answers `GET /track/{id}` with the track of that id; anything else is a test
    failure."""
    by_id = {t["id"]: t for t in tracks}

    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.deezer.com"
        kind, _, deezer_id = request.url.path.strip("/").partition("/")
        assert kind == "track"
        track = by_id.get(int(deezer_id))
        if track is None:
            return httpx.Response(200, json={"error": {"code": 800, "message": "no data"}})
        return httpx.Response(200, json=track)

    return reply


async def download(client, *deezer_ids, album=None) -> httpx.Response:
    body: dict = {"deezer_ids": list(deezer_ids)}
    if album is not None:
        body["album"] = album
    return await client.post("/api/discovery/search/downloads", json=body)


def statuses(rows):
    return [r["request"] and r["request"]["status"] for r in rows]


async def test_each_picked_track_becomes_a_request_with_deezers_text(
    client, queue, http_wire, downloader
):
    http_wire.respond(recorded("deezer/track"))

    response = await download(client, 945382)
    await run_jobs(queue)

    assert response.status_code == 200, response.text
    assert http_wire.request.url.path == "/track/945382"
    [row] = response.json()["tracks"]
    assert row["deezer_id"] == 945382
    assert row["match_key"] == "pixies\nwave of mutilation"
    assert row["request"]["status"] == "requested"
    [payload] = downloader.payloads
    assert {k: v for k, v in payload.items() if k != "request_id"} == {
        "artist": "Pixies",
        "title": "Wave of Mutilation",
        "album": "Doolittle",
        "duration": 123,
        "recording_id": None,
    }


async def test_the_album_page_can_name_the_album_instead(client, queue, http_wire, downloader):
    http_wire.respond(deezer_tracks(deezer_track(1, "Song", "Artist")))

    await download(client, 1, album="Death to the Artist")
    await run_jobs(queue)

    assert downloader.payloads[0]["album"] == "Death to the Artist"


async def test_several_picks_each_get_one_request(client, queue, http_wire, downloader):
    http_wire.respond(
        deezer_tracks(deezer_track(1, "One", "Artist"), deezer_track(2, "Two", "Artist"))
    )

    response = await download(client, 1, 2, 1)
    await run_jobs(queue)

    assert [r["deezer_id"] for r in response.json()["tracks"]] == [1, 2]
    assert sorted(p["title"] for p in downloader.payloads) == ["One", "Two"]


async def test_the_request_text_is_deezers_not_the_pages(client, queue, http_wire, downloader):
    # Whatever the browser shows, only the id travels.
    http_wire.respond(deezer_tracks(deezer_track(1, "Deezer's Title", "Deezer's Artist")))

    await download(client, 1)
    await run_jobs(queue)

    assert (downloader.payloads[0]["artist"], downloader.payloads[0]["title"]) == (
        "Deezer's Artist",
        "Deezer's Title",
    )


async def test_without_a_downloader_nothing_is_requested(client, http_wire):
    response = await download(client, 1)

    assert response.status_code == 409
    assert http_wire.requests == []


async def test_a_track_in_the_library_cannot_be_requested(
    client, queue, http_wire, downloader, session_maker
):
    await add_to_library(session_maker, "Song", "Artist")
    http_wire.respond(
        deezer_tracks(deezer_track(1, "  SONG ", "artist"), deezer_track(2, "Other", "Artist"))
    )

    response = await download(client, 2, 1)
    await run_jobs(queue)

    assert response.status_code == 409
    assert response.json()["detail"] == "This track is already in the Library."
    assert downloader.payloads == []


async def test_a_track_already_requested_keeps_its_request(client, queue, http_wire, downloader):
    http_wire.respond(deezer_tracks(deezer_track(1, "Song", "Artist")))

    await download(client, 1)
    await download(client, 1)
    await run_jobs(queue)

    assert len(downloader.payloads) == 1


async def test_the_same_song_on_another_row_shares_the_request(
    client, queue, http_wire, downloader
):
    # "Here Comes Your Man" on the album and on a best-of: two Deezer tracks, one song.
    http_wire.respond(
        deezer_tracks(deezer_track(1, "Song", "Artist"), deezer_track(2, "song", "ARTIST"))
    )

    await download(client, 1)
    response = await download(client, 2)
    await run_jobs(queue)

    assert len(downloader.payloads) == 1
    assert statuses(response.json()["tracks"]) == ["requested"]


async def test_a_failed_request_shows_and_can_be_picked_again(client, queue, http_wire, downloader):
    http_wire.respond(deezer_tracks(deezer_track(1, "Song", "Artist")))
    downloader.failing = True
    await download(client, 1)
    await run_jobs(queue)
    downloader.failing = False

    response = await download(client, 1)
    await run_jobs(queue)

    assert len(downloader.payloads) == 2
    assert statuses(response.json()["tracks"]) == ["requested"]


async def test_search_rows_show_the_request_state(client, queue, http_wire, downloader):
    track = deezer_track(1, "Song", "Artist")
    http_wire.respond(deezer_tracks(track))
    await download(client, 1)
    await run_jobs(queue)
    http_wire.respond(lambda request: httpx.Response(200, json={"data": [track], "total": 1}))

    tracks = (await client.get("/api/discovery/search", params={"q": "song"})).json()["tracks"]

    assert statuses(tracks) == ["requested"]


async def test_deezer_failing_is_502_and_requests_nothing(client, queue, http_wire, downloader):
    http_wire.respond(deezer_tracks(deezer_track(1, "Song", "Artist")))

    # 2 is unknown to Deezer: an error body.
    response = await download(client, 1, 2)
    await run_jobs(queue)

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't reach Deezer"
    assert downloader.payloads == []


async def test_a_search_request_shows_on_a_playlist_row_of_the_same_song(
    client, queue, http_wire, downloader
):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Song", "Artist")])
    http_wire.respond(deezer_tracks(deezer_track(1, "Song", "Artist")))

    await download(client, 1)
    await run_jobs(queue)

    assert statuses((await page(client, playlist_id))["tracks"]) == ["requested"]


async def test_a_playlist_request_shows_on_a_search_row_of_the_same_song(
    client, queue, http_wire, downloader
):
    playlist_id = await store_playlist(
        client, queue, http_wire, [lb_track("Song", "Artist", mbid="song-recording")]
    )
    [track] = (await page(client, playlist_id))["tracks"]
    await client.post(
        f"/api/discovery/playlists/{playlist_id}/downloads", json={"track_ids": [track["id"]]}
    )
    await run_jobs(queue)
    found = deezer_track(1, "Song", "Artist")
    http_wire.respond(lambda request: httpx.Response(200, json={"data": [found], "total": 1}))

    tracks = (await client.get("/api/discovery/search", params={"q": "song"})).json()["tracks"]

    assert statuses(tracks) == ["requested"]
