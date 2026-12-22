"""Download requests from the Library and Discovery fulfilled from Soulseek: Bears searches slskd,
downloads one file into the downloads folder, moves it into the import folder and reports the
arrival; the Downloader page shows each request while it runs and after it ends.

slskd is the fake in `conftest.py`, answering from the recorded replies; a test moves a transfer
on (`slskd.finish(...)` writes the file where slskd would)."""

import asyncio
import copy
import re

import httpx
import pytest

from bears.core.library import scan as scan_module
from bears.core.tags import TrackTags, write_tags
from bears.modules.downloader.supervisor import Supervisor
from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import lb_track, page, run_jobs, store_playlist

# The best file in the recorded search ("a-ha Take On Me"): electroneering2880's
# "1 - Take On Me.flac" (FLAC 16-bit, 228 s; a free upload slot, the fastest of the FLACs).
FIRST_PEER = "electroneering2880"
FIRST_FILE = "1 - Take On Me.flac"


async def until(condition, timeout: float = 5.0):
    """Wait (really) until `condition()` (sync or async) is truthy; returns its value."""
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        value = condition()
        if asyncio.iscoroutine(value):
            value = await value
        if value:
            return value
        assert asyncio.get_running_loop().time() < deadline, "timed out waiting"
        await asyncio.sleep(0.005)


async def sections(client) -> dict:
    response = await client.get("/api/downloader/requests")
    assert response.status_code == 200, response.text
    return response.json()


def titles(section: list[dict]) -> list[str]:
    return [r["title"] for r in section]


async def in_section(client, name: str, count: int = 1, state: str | None = None) -> list[dict]:
    """Wait until the Downloader page's section `name` holds `count` requests (all in `state`,
    when given)."""

    async def check():
        found = (await sections(client))[name]
        if len(found) != count or (state and any(r["state"] != state for r in found)):
            return None
        return found

    return await until(check)


async def discovery_request(client, queue, http_wire, slskd, title="Take On Me", **track) -> int:
    """Pick one Playlist track (a-ha, 228 s) to download; returns its Download request id."""
    track.setdefault("artist", "a-ha")
    track.setdefault("duration", 228_000)
    playlist_id = await store_playlist(
        client, queue, http_wire, [lb_track(title, track.pop("artist"), **track)]
    )
    http_wire.respond(slskd.handle)  # store_playlist answered ListenBrainz
    (row,) = (await page(client, playlist_id))["tracks"]
    response = await client.post(
        f"/api/discovery/playlists/{playlist_id}/downloads", json={"track_ids": [row["id"]]}
    )
    assert response.status_code == 200, response.text
    await run_jobs(queue)
    return playlist_id


async def discovery_status(client, playlist_id) -> dict | None:
    (row,) = (await page(client, playlist_id))["tracks"]
    return row["request"]


# --- Fulfilled ----------------------------------------------------------------------------------


async def test_a_discovery_request_arrives_in_the_import_folder(
    client, queue, http_wire, slskd, supervisor, folders
):
    playlist_id = await discovery_request(client, queue, http_wire, slskd)

    (active,) = await in_section(client, "active", state="queued-remote")
    assert active["origin"] == "discovery"
    assert (active["artist"], active["title"], active["duration"]) == ("a-ha", "Take On Me", 228)
    assert active["attempt"] == {"peer": FIRST_PEER, "file": FIRST_FILE, "quality": "FLAC 16-bit"}
    assert slskd.searches == ["a-ha Take On Me"]

    slskd.finish(slskd.only_transfer())
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert (folders["import"] / FIRST_FILE).is_file()
    assert list(folders["downloads"].iterdir()) == []
    assert (await discovery_status(client, playlist_id))["status"] == "arrived"
    body = await sections(client)
    assert body["active"] == body["queued"] == body["needs_you"] == []


@pytest.fixture
def track(folders, audio_file):
    def _make(relpath: str, **tags):
        path = audio_file("mp3", dest=folders["music"] / relpath)
        write_tags(path, TrackTags(**tags))
        return path

    return _make


def without_lengths(responses: list[dict]) -> list[dict]:
    """The recorded responses with no file lengths, as from peers whose client doesn't report
    them (the Library's test tracks are a second long, the recorded files nearly 4 minutes)."""
    changed = copy.deepcopy(responses)
    for response in changed:
        for file in response["files"]:
            file.pop("length", None)
    return changed


async def library_request(client, track) -> int:
    """Redownload one Library track (a-ha, "Take On Me"); returns the Library track's id."""
    track("a-ha/01.mp3", title="Take On Me", artist="a-ha", album="Hunting High and Low")
    await scan_module.scan_library()
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    (row,) = (await client.get(f"/api/library/albums/{album['id']}")).json()["tracks"]
    response = await client.post(f"/api/library/tracks/{row['id']}/redownload")
    assert response.status_code == 200, response.text
    return row["id"]


async def library_status(client) -> dict | None:
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    (row,) = (await client.get(f"/api/library/albums/{album['id']}")).json()["tracks"]
    return row["download"]


async def test_a_library_redownload_arrives_with_its_progress_shown_meanwhile(
    client, queue, slskd, supervisor, folders, track
):
    slskd.responses = without_lengths(recorded("slskd/search_responses"))
    await library_request(client, track)
    await run_jobs(queue)
    await in_section(client, "active", state="queued-remote")

    transfer = slskd.only_transfer()
    half = slskd.transfers[transfer]["size"] // 2
    slskd.start(transfer, done=half, speed=1_500_000)
    (active,) = await in_section(client, "active", state="downloading")

    assert active["origin"] == "redownload"
    assert active["progress"] == pytest.approx(0.5)
    assert active["speed"] == 1_500_000
    assert (await library_status(client))["status"] == "requested"

    slskd.finish(transfer)
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert (folders["import"] / FIRST_FILE).is_file()
    assert (await library_status(client))["status"] == "arrived"


async def test_a_taken_name_in_the_import_folder_gets_a_number(
    client, queue, http_wire, slskd, supervisor, folders
):
    (folders["import"] / FIRST_FILE).write_bytes(b"someone else's file")
    slskd.finish_at_once = True

    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "finished")

    assert (folders["import"] / FIRST_FILE).read_bytes() == b"someone else's file"
    assert (folders["import"] / "1 - Take On Me (2).flac").is_file()


# --- Failed -------------------------------------------------------------------------------------


async def test_nothing_that_qualifies_fails_the_request_with_a_reason(
    client, queue, http_wire, slskd, supervisor
):
    # The recorded files are all 3:47-3:49 long: none is within 10 s of a 3-minute track.
    playlist_id = await discovery_request(client, queue, http_wire, slskd, duration=180_000)

    (failed,) = await in_section(client, "finished")

    assert failed["state"] == "failed"
    assert failed["error"] == "Nothing found on Soulseek."
    assert slskd.transfers == {}
    status = await discovery_status(client, playlist_id)
    assert (status["status"], status["error"]) == ("failed", "Nothing found on Soulseek.")


async def test_a_file_whose_name_lacks_a_word_of_the_title_doesnt_qualify(
    client, queue, http_wire, slskd, supervisor
):
    await discovery_request(client, queue, http_wire, slskd, title="Take On Me Again")

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == "Nothing found on Soulseek."


async def test_accents_and_case_dont_stop_a_file_from_qualifying(
    client, queue, http_wire, slskd, supervisor
):
    await discovery_request(client, queue, http_wire, slskd, title="TAKE ÖN ME")

    (active,) = await in_section(client, "active", state="queued-remote")

    assert active["attempt"]["file"] == FIRST_FILE


async def test_a_transfer_the_peer_turns_down_fails_the_request(
    client, queue, http_wire, slskd, supervisor, folders
):
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")

    slskd.reject(slskd.only_transfer())
    (failed,) = await in_section(client, "finished")

    assert failed["state"] == "failed"
    assert failed["error"] == (
        f"The Soulseek download from {FIRST_PEER} didn't work out: turned down by the peer."
    )
    assert (await discovery_status(client, playlist_id))["status"] == "failed"
    assert list(folders["import"].iterdir()) == []


async def test_a_peer_that_isnt_online_fails_the_request(
    client, queue, http_wire, slskd, supervisor
):
    slskd.offline.add(FIRST_PEER)

    await discovery_request(client, queue, http_wire, slskd)
    (failed,) = await in_section(client, "finished")

    assert failed["error"] == (
        f"The Soulseek download from {FIRST_PEER} didn't work out: {FIRST_PEER} isn't online."
    )


async def test_slskd_out_of_reach_fails_the_request(client, queue, http_wire, slskd, supervisor):
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")

    http_wire.respond(lambda request: httpx.Response(503))
    (failed,) = await in_section(client, "finished")

    assert failed["error"] == "Couldn't reach slskd."
    http_wire.respond(slskd.handle)
    assert (await discovery_status(client, playlist_id))["status"] == "failed"


# --- Cancelled ----------------------------------------------------------------------------------


async def test_a_library_track_removed_cancels_its_running_download(
    client, queue, slskd, supervisor, folders, track
):
    slskd.responses = without_lengths(recorded("slskd/search_responses"))
    await library_request(client, track)
    await run_jobs(queue)
    await in_section(client, "active", state="queued-remote")
    transfer = slskd.only_transfer()

    (folders["music"] / "a-ha" / "01.mp3").unlink()
    await scan_module.scan_library()
    (cancelled,) = await in_section(client, "finished")

    assert cancelled["state"] == "cancelled"
    assert slskd.cancelled == [transfer]
    assert list(folders["downloads"].iterdir()) == []


async def test_cancel_on_the_page_stops_the_transfer_and_frees_the_track(
    client, queue, http_wire, slskd, supervisor
):
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    (active,) = await in_section(client, "active", state="queued-remote")

    response = await client.post(f"/api/downloader/requests/{active['id']}/cancel")

    assert response.status_code == 204
    (cancelled,) = await in_section(client, "finished")
    assert cancelled["state"] == "cancelled"
    await until(lambda: slskd.cancelled == [slskd.only_transfer()])
    # The Playlist row offers the track again.
    assert await discovery_status(client, playlist_id) is None


async def test_a_finished_request_cant_be_cancelled(client, queue, http_wire, slskd, supervisor):
    slskd.finish_at_once = True
    await discovery_request(client, queue, http_wire, slskd)
    (done,) = await in_section(client, "finished")

    response = await client.post(f"/api/downloader/requests/{done['id']}/cancel")

    assert response.status_code == 409
    assert response.json()["detail"] == "This download has already ended."
    missing = await client.post("/api/downloader/requests/999/cancel")
    assert missing.status_code == 404


# --- Running several, and restarts --------------------------------------------------------------

ARTISTS = ["a-ha", "A1", "Aqua", "Hurts"]


async def four_requests(client, queue, http_wire, slskd) -> int:
    """Pick four Playlist tracks, all "Take On Me" by different artists (the search answers the
    recorded responses for each, with the artist's name in the peers' folders in place of
    a-ha's); returns the Playlist's id."""
    for artist in ARTISTS:
        responses = copy.deepcopy(slskd.responses)
        for reply in responses:
            for shared in reply["files"]:
                shared["filename"] = re.sub(r"a[‐-]ha", artist, shared["filename"], flags=re.I)
        slskd.responses_for[f"{artist} Take On Me"] = responses
    playlist_id = await store_playlist(
        client,
        queue,
        http_wire,
        [lb_track("Take On Me", artist, mbid="", duration=228_000) for artist in ARTISTS],
    )
    http_wire.respond(slskd.handle)
    tracks = (await page(client, playlist_id))["tracks"]
    response = await client.post(
        f"/api/discovery/playlists/{playlist_id}/downloads",
        json={"track_ids": [t["id"] for t in tracks]},
    )
    assert response.status_code == 200, response.text
    await run_jobs(queue)
    return playlist_id


async def test_three_requests_download_at_once_and_the_fourth_waits(
    client, queue, http_wire, slskd, supervisor
):
    await four_requests(client, queue, http_wire, slskd)

    active = await in_section(client, "active", count=3, state="queued-remote")
    (queued,) = (await sections(client))["queued"]

    assert [r["artist"] for r in active] == ARTISTS[:3]
    assert (queued["artist"], queued["state"]) == ("Hurts", "queued")

    slskd.finish(next(iter(slskd.transfers)))
    (done,) = await in_section(client, "finished")
    active = await in_section(client, "active", count=3, state="queued-remote")
    assert {r["artist"] for r in active} == set(ARTISTS) - {done["artist"]}
    assert (await sections(client))["queued"] == []


async def test_cancel_on_the_page_drops_a_queued_request(
    client, queue, http_wire, slskd, supervisor
):
    await four_requests(client, queue, http_wire, slskd)
    await in_section(client, "active", count=3, state="queued-remote")
    (queued,) = (await sections(client))["queued"]

    response = await client.post(f"/api/downloader/requests/{queued['id']}/cancel")

    assert response.status_code == 204
    body = await sections(client)
    assert body["queued"] == []
    assert [(r["artist"], r["state"]) for r in body["finished"]] == [("Hurts", "cancelled")]
    assert len(slskd.searches) == 3


async def test_after_a_restart_unfinished_requests_pick_up_again(
    client, queue, http_wire, slskd, supervisor, folders
):
    await four_requests(client, queue, http_wire, slskd)
    await in_section(client, "active", count=3, state="queued-remote")
    first = next(iter(slskd.transfers))

    await supervisor.stop()
    slskd.finish(first)  # slskd carried on meanwhile
    restarted = Supervisor()
    restarted.start()
    try:
        (done,) = await in_section(client, "finished")
        # The running ones picked their transfers up again, and the queued one started.
        active = await in_section(client, "active", count=3, state="queued-remote")
    finally:
        await restarted.stop()

    assert done["state"] == "sent"
    assert {r["artist"] for r in active} == set(ARTISTS) - {done["artist"]}
    assert (folders["import"] / FIRST_FILE).is_file()
    assert len(slskd.searches) == 4
    assert len(slskd.transfers) == 4
