"""Download requests from the Library and Discovery fulfilled from Soulseek: Bears searches slskd,
downloads one file into the downloads folder, moves it into the import folder and reports the
arrival; the Downloader page shows each request while it runs and after it ends.

slskd is the fake in `conftest.py`, answering from the recorded replies; a test moves a transfer
on (`slskd.finish(...)` writes the file where slskd would)."""

import httpx
import pytest

from bears.core.library import scan as scan_module
from bears.modules.downloader.supervisor import Supervisor
from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import run_jobs
from bears.tests.modules.downloader.helpers import (
    ARTISTS,
    FIRST_FILE,
    FIRST_PEER,
    discovery_request,
    discovery_status,
    four_requests,
    in_section,
    library_request,
    library_status,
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
    assert (await discovery_status(client, playlist_id))["status"] == "arrived"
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
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    # The recorded files are all 3:47-3:49 long: none is within 10 s of a 3-minute track.
    playlist_id = await discovery_request(client, queue, http_wire, slskd, duration=180_000)

    (failed,) = await in_section(client, "finished")

    assert failed["state"] == "failed"
    assert failed["error"] == "Nothing found on Soulseek. YouTube is turned off."
    assert slskd.transfers == {}
    status = await discovery_status(client, playlist_id)
    assert (status["status"], status["error"]) == ("failed", failed["error"])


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
