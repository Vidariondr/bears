"""Picking Playlist tracks to download: once something fulfils Download requests, each picked track
becomes one Download request, and every Playlist with the same track shows its state."""

from bears.config import settings
from bears.tests.modules.discovery.helpers import (
    add_to_library,
    lb_track,
    page,
    run_jobs,
    store_playlist,
)

EMERALD = "4b8ac19a-3333-4261-9f81-fe5efd5383a0"
LATER_PLAYLIST = "8f2c0d7e-0000-4000-8000-000000000002"


async def download(client, playlist_id, *track_ids):
    return await client.post(
        f"/api/discovery/playlists/{playlist_id}/downloads", json={"track_ids": list(track_ids)}
    )


async def test_without_a_downloader_the_page_offers_no_downloads(client, queue, http_wire):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    body = await page(client, playlist_id)
    assert body["downloads_available"] is False

    response = await download(client, playlist_id, body["tracks"][0]["id"])

    assert response.status_code == 409
    assert response.json()["detail"]


async def test_with_the_downloader_module_disabled_the_page_offers_no_downloads(
    client, queue, http_wire, downloader, monkeypatch
):
    monkeypatch.setattr(settings, "disabled_modules", "downloader")
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    body = await page(client, playlist_id)
    assert body["downloads_available"] is False

    response = await download(client, playlist_id, body["tracks"][0]["id"])

    assert response.status_code == 409


async def test_each_picked_track_becomes_one_download_request(client, queue, http_wire, downloader):
    playlist_id = await store_playlist(
        client,
        queue,
        http_wire,
        [
            lb_track(
                "Emerald Rush", "Jon Hopkins", mbid=EMERALD, album="Singularity", duration=336_000
            ),
            lb_track("Spoken", "Hidden Orchestra", album="Archipelago", duration=344_640),
            lb_track("Not Picked", "Someone"),
        ],
    )
    before = await page(client, playlist_id)
    assert before["downloads_available"] is True
    assert [t["request"] for t in before["tracks"]] == [None, None, None]
    emerald, spoken, _ = before["tracks"]

    response = await download(client, playlist_id, emerald["id"], spoken["id"])
    await run_jobs(queue)

    assert response.status_code == 200, response.text
    assert [t["request"] and t["request"]["status"] for t in response.json()["tracks"]] == [
        "requested",
        "requested",
        None,
    ]
    first, second = sorted(downloader.payloads, key=lambda p: p["request_id"])
    assert {k: v for k, v in first.items() if k != "request_id"} == {
        "artist": "Jon Hopkins",
        "title": "Emerald Rush",
        "album": "Singularity",
        "duration": 336,
        "recording_id": EMERALD,
    }
    assert (second["title"], second["duration"], second["album"]) == ("Spoken", 345, "Archipelago")
    assert second["recording_id"] == "no-library-Spoken"
    after = await page(client, playlist_id)
    assert [t["request"] and t["request"]["status"] for t in after["tracks"]] == [
        "requested",
        "requested",
        None,
    ]


async def test_a_track_already_requested_is_not_requested_again(
    client, queue, http_wire, downloader
):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    [track] = (await page(client, playlist_id))["tracks"]
    await download(client, playlist_id, track["id"])
    await download(client, playlist_id, track["id"])
    await run_jobs(queue)

    assert len(downloader.payloads) == 1


async def test_a_failed_request_shows_and_can_be_picked_again(client, queue, http_wire, downloader):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    [track] = (await page(client, playlist_id))["tracks"]
    downloader.failing = True
    await download(client, playlist_id, track["id"])
    await run_jobs(queue)

    [failed] = (await page(client, playlist_id))["tracks"]
    assert failed["request"]["status"] == "failed"
    assert failed["request"]["error"] == "nothing found on Soulseek"

    downloader.failing = False
    await download(client, playlist_id, track["id"])
    await run_jobs(queue)

    assert len(downloader.payloads) == 2
    [again] = (await page(client, playlist_id))["tracks"]
    assert again["request"]["status"] == "requested"


async def test_a_track_in_the_library_cannot_be_requested(
    client, queue, http_wire, downloader, session_maker
):
    await add_to_library(session_maker, "Spoken", "Hidden")
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    [track] = (await page(client, playlist_id))["tracks"]

    response = await download(client, playlist_id, track["id"])
    await run_jobs(queue)

    assert response.status_code == 409
    assert downloader.payloads == []


async def test_a_track_of_another_playlist_cannot_be_requested_from_this_one(
    client, queue, http_wire, downloader
):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    [track] = (await page(client, playlist_id))["tracks"]

    response = await download(client, playlist_id + 1, track["id"])

    assert response.status_code == 404
    assert downloader.payloads == []


async def test_the_request_state_shows_on_the_same_track_in_every_playlist(
    client, queue, http_wire, downloader
):
    first_id = await store_playlist(
        client,
        queue,
        http_wire,
        [
            lb_track("Emerald Rush", "Jon Hopkins", mbid=EMERALD),
            lb_track("Song", "Artist", mbid="song-recording"),
        ],
    )
    first = (await page(client, first_id))["tracks"]
    await download(client, first_id, *(t["id"] for t in first))
    await run_jobs(queue)
    # A later Playlist of the same series: tracks stored again, as their own rows.
    await client.delete(f"/api/discovery/playlists/{first_id}")
    later_id = await store_playlist(
        client,
        queue,
        http_wire,
        [
            # The same recording, spelled differently.
            lb_track("Emerald Rush (Original Mix)", "Jon Hopkins", mbid=EMERALD),
            # No recording MBID, but the same artist + title, normalised.
            lb_track("  SONG ", "artist", mbid=""),
            # Near-misses that must not share the request: another recording MBID (another
            # recording of the same song), another title or artist.
            lb_track("Song", "Artist", mbid="another-song-recording"),
            lb_track("Song (Live)", "Artist"),
            lb_track("Song (Remix)", "Artist"),
            lb_track("Song", "Another Artist"),
        ],
        playlist_mbid=LATER_PLAYLIST,
    )

    later = (await page(client, later_id))["tracks"]

    assert [t["request"] and t["request"]["status"] for t in later] == [
        "requested",
        "requested",
        None,
        None,
        None,
        None,
    ]


async def test_another_recording_of_a_requested_track_gets_its_own_request(
    client, queue, http_wire, downloader
):
    playlist_id = await store_playlist(
        client,
        queue,
        http_wire,
        [
            lb_track("Song", "Artist", mbid="studio-take"),
            lb_track("Song", "Artist", mbid="live-take"),
        ],
    )
    studio, live = (await page(client, playlist_id))["tracks"]
    await download(client, playlist_id, studio["id"])

    response = await download(client, playlist_id, live["id"])
    await run_jobs(queue)

    assert response.status_code == 200
    assert [p["recording_id"] for p in downloader.payloads] == ["studio-take", "live-take"]
