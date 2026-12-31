"""Download requests from the Library and Discovery fulfilled from Soulseek: Bears searches slskd,
downloads one file into the downloads folder, moves it into the import folder and reports the
arrival; the Downloader page shows each request while it runs and after it ends.

slskd is the fake in `conftest.py`, answering from the recorded replies; a test moves a transfer
on (`slskd.finish(...)` writes the file where slskd would)."""

import asyncio

import pytest

from bears.config import settings
from bears.core.library import download_requests, register_file
from bears.core.library import scan as scan_module
from bears.modules.downloader.supervisor import Supervisor
from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import run_jobs
from bears.tests.modules.downloader.helpers import (
    ARTISTS,
    FIRST_FILE,
    FIRST_PEER,
    album_track,
    attempts_made,
    discovery_request,
    discovery_shows,
    discovery_status,
    four_requests,
    in_section,
    library_request,
    library_shows,
    many_peers,
    missing_request,
    sections,
    until,
    without_lengths,
)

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
    await discovery_shows(client, playlist_id, "arrived")
    body = await sections(client)
    assert body["active"] == body["queued"] == body["needs_you"] == []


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
    await library_shows(client, "requested")

    slskd.finish(transfer)
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert (folders["import"] / FIRST_FILE).is_file()
    await library_shows(client, "arrived")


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
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    # The recorded files are all 3:47-3:49 long: none is within 10 s of a 3-minute track.
    playlist_id = await discovery_request(client, queue, http_wire, slskd, duration=180_000)

    (failed,) = await in_section(client, "finished")

    assert failed["state"] == "failed"
    assert failed["error"] == "Nothing found on Soulseek. YouTube is turned off."
    assert slskd.transfers == {}
    status = await discovery_shows(client, playlist_id, "failed")
    assert status["error"] == failed["error"]


async def test_a_file_whose_name_lacks_a_word_of_the_title_doesnt_qualify(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    await discovery_request(client, queue, http_wire, slskd, title="Take On Me Again")

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == "Nothing found on Soulseek. YouTube is turned off."


async def test_accents_and_case_dont_stop_a_file_from_qualifying(
    client, queue, http_wire, slskd, supervisor
):
    await discovery_request(client, queue, http_wire, slskd, title="TAKE ÖN ME")

    (active,) = await in_section(client, "active", state="queued-remote")

    assert active["attempt"]["file"] == FIRST_FILE


async def test_slskd_out_of_reach_fails_the_request_when_soulseek_is_the_only_source(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.unreachable = lambda request: True
    playlist_id = await discovery_request(client, queue, http_wire, slskd)

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == "Couldn't reach Soulseek (see Settings). YouTube is turned off."
    await discovery_shows(client, playlist_id, "failed")


async def test_slskd_out_of_reach_moves_the_request_on_to_youtube(
    client, queue, http_wire, slskd, youtube, supervisor
):
    slskd.unreachable = lambda request: True
    await discovery_request(client, queue, http_wire, slskd)

    (waiting,) = await in_section(client, "needs_you", state="waiting-for-pick")

    assert waiting["source"] == "youtube"
    assert len(waiting["youtube_options"]) == 5


async def test_without_a_slskd_address_soulseek_is_skipped(
    client, queue, http_wire, slskd, supervisor, soulseek_only, monkeypatch
):
    monkeypatch.setattr(settings, "slskd_url", "")
    await discovery_request(client, queue, http_wire, slskd)

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == "Soulseek isn't set up (see Settings). YouTube is turned off."
    assert slskd.searches == []


async def test_slskd_going_away_mid_transfer_abandons_that_file_and_tries_the_next(
    client, queue, http_wire, slskd, supervisor, folders
):
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    first = slskd.only_transfer()
    (folders["downloads"] / slskd.destinations[first]).mkdir()  # slskd had started on it

    # Asking about the first transfer fails; the rest of slskd still answers.
    slskd.unreachable = lambda r: r.method == "GET" and r.url.path.endswith(f"/{first}")
    request = await attempts_made(client, slskd, 2)

    assert request["attempts"][0]["outcome"] == "couldn't reach Soulseek"
    assert slskd.cancelled == [first]
    assert not (folders["downloads"] / slskd.destinations[first]).exists()


async def test_a_finished_file_missing_from_bears_folder_says_where_it_looked(
    client, queue, http_wire, slskd, supervisor, folders
):
    # slskd finished it somewhere else (its downloads folder is another host folder): Bears'
    # folder for it holds nothing.
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    first = slskd.only_transfer()
    slskd.finish(first).unlink()

    request = await attempts_made(client, slskd, 2)

    looked_in = folders["downloads"] / slskd.destinations[first]
    assert request["attempts"][0]["outcome"] == (
        f"slskd finished the file, but it isn't in {looked_in}: slskd's downloads folder must be "
        f"the same folder on the host as Bears' {settings.downloads_dir}"
    )


async def test_any_other_trouble_fails_the_request_without_blaming_soulseek(
    client, queue, http_wire, slskd, supervisor
):
    def broken(request) -> bool:
        raise RuntimeError("a bug")

    slskd.unreachable = broken
    await discovery_request(client, queue, http_wire, slskd)

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == "Something went wrong while downloading."


async def test_a_search_is_deleted_from_slskd_even_when_reading_it_fails(
    client, queue, http_wire, slskd, youtube, supervisor
):
    slskd.unreachable = lambda request: request.url.path.endswith("/responses")
    await discovery_request(client, queue, http_wire, slskd)

    await in_section(client, "needs_you", state="waiting-for-pick")

    assert slskd.searches == ["a-ha Take On Me"]
    assert slskd.deleted_searches == 1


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


async def test_a_missing_track_filled_another_way_cancels_its_running_download(
    client, queue, http_wire, slskd, supervisor, folders, track
):
    await missing_request(client, queue, http_wire, slskd, track)
    (active,) = await in_section(client, "active", state="queued-remote")
    assert active["origin"] == "missing"
    transfer = slskd.only_transfer()

    await register_file(album_track(track, 2))  # another Accept fills it

    (cancelled,) = await in_section(client, "finished", state="cancelled")
    assert cancelled["id"] == active["id"]
    await until(lambda: slskd.cancelled == [transfer])
    await until(lambda: list(folders["downloads"].iterdir()) == [])


async def test_cancel_during_a_search_stops_it_and_deletes_it_from_slskd(
    client, queue, http_wire, slskd, supervisor
):
    slskd.searching = True  # still collecting responses
    await discovery_request(client, queue, http_wire, slskd)
    (active,) = await in_section(client, "active", state="searching")
    await until(lambda: slskd.searches)

    response = await client.post(f"/api/downloader/requests/{active['id']}/cancel")

    assert response.status_code == 204
    await until(lambda: slskd.deleted_searches == 1)
    await in_section(client, "finished", state="cancelled")
    assert not [r for r in http_wire.requests if r.url.path.endswith("/responses")]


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


async def test_a_stop_while_a_file_is_being_sent_finishes_sending_it_after_a_restart(
    client, queue, http_wire, slskd, supervisor, folders, monkeypatch
):
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    real_arrival = download_requests.record_arrival
    arrival_recorded = asyncio.Event()

    async def the_app_stops_right_after(request_id, path):
        arrived = await real_arrival(request_id, path)
        arrival_recorded.set()
        await asyncio.Event().wait()  # never returns: the supervisor is stopped here
        return arrived

    monkeypatch.setattr(download_requests, "record_arrival", the_app_stops_right_after)
    slskd.finish(slskd.only_transfer())
    await until(arrival_recorded.is_set)
    await supervisor.stop()
    monkeypatch.setattr(download_requests, "record_arrival", real_arrival)

    restarted = Supervisor()
    restarted.start()
    try:
        (done,) = await in_section(client, "finished")
    finally:
        await restarted.stop()

    assert done["state"] == "sent"
    assert [p.name for p in folders["import"].iterdir()] == [FIRST_FILE]
    assert list(folders["downloads"].iterdir()) == []
    await discovery_shows(client, playlist_id, "arrived")
    assert len(slskd.transfers) == 1
