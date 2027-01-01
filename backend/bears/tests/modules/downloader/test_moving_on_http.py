"""One bad peer doesn't stall or fail a request: Bears moves on to the next Soulseek file when a
transfer fails, the peer isn't online or nothing arrives for the stuck timeout, gives up after 5
Soulseek tries (which asks are tries: `test_soulseek_tries_http.py`), and a failed request can be
tried again (from the Downloader page or its Library row), skipping the files already tried.
The page shows each attempt under "What was tried".

slskd is the fake in `conftest.py`; the clock stands still until a test moves it on."""

import asyncio

import pytest

from bears.core.library import download_requests
from bears.tests.modules.discovery.helpers import run_jobs
from bears.tests.modules.downloader.helpers import (
    ARTISTS,
    attempts_made,
    discovery_request,
    discovery_shows,
    download_missing,
    four_requests,
    in_section,
    latest,
    library_request,
    library_shows,
    many_peers,
    missing_request,
    missing_shows,
    sections,
    set_settings,
    stuck,
    until,
)

FILE_SIZE = 9_362_277


def fail(slskd, transfer_id: str, state: str) -> None:
    slskd.transfers[transfer_id]["state"] = state


# --- Moving on ----------------------------------------------------------------------------------


async def test_a_turned_down_transfer_moves_on_to_the_next_file(
    client, queue, http_wire, slskd, supervisor, folders
):
    slskd.responses = many_peers(3)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    first = latest(slskd)

    slskd.reject(first)
    request = await attempts_made(client, slskd, 2)

    first_try, second_try = request["attempts"]
    assert first_try["outcome"] == "turned down by the peer"
    assert first_try["file"] == "01 - Take On Me.mp3"
    assert first_try["source"] == "soulseek"
    assert first_try["quality"] == "MP3 320"
    assert second_try["outcome"] is None
    assert second_try["peer"] != first_try["peer"]
    assert request["attempt"]["peer"] == second_try["peer"]
    await discovery_shows(client, playlist_id, "requested")

    slskd.finish(latest(slskd))
    (done,) = await in_section(client, "finished")
    assert done["state"] == "sent"
    assert [a["outcome"] for a in done["attempts"]] == ["turned down by the peer", None]
    assert list(folders["downloads"].iterdir()) == []


@pytest.mark.parametrize(
    ("state", "outcome"),
    [
        ("Completed, Errored", "the transfer broke off"),
        ("Completed, Aborted", "the transfer broke off"),
        ("Completed, TimedOut", "timed out"),
        ("Completed, Cancelled", "cancelled outside Bears"),
    ],
)
async def test_a_transfer_that_breaks_off_moves_on(
    client, queue, http_wire, slskd, supervisor, state, outcome
):
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")

    fail(slskd, latest(slskd), state)
    request = await attempts_made(client, slskd, 2)

    assert request["attempts"][0]["outcome"] == outcome
    assert len(slskd.transfers) == 2


async def test_a_peer_that_isnt_online_moves_on(client, queue, http_wire, slskd, supervisor):
    slskd.responses = many_peers(2)
    slskd.offline.add("peer1")

    await discovery_request(client, queue, http_wire, slskd)
    request = await attempts_made(client, slskd, 2, transfers=1)

    assert request["attempts"][0]["peer"] == "peer1"
    assert request["attempts"][0]["outcome"] == "peer1 isn't online"
    assert request["attempt"]["peer"] == "peer2"


async def test_a_transfer_stuck_in_the_peers_queue_is_cancelled_and_the_next_file_tried(
    client, queue, http_wire, slskd, supervisor, fake_clock, folders
):
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    stuck = latest(slskd)

    fake_clock.advance(minutes=9)
    await until(lambda: len(slskd.transfers) == 1)  # still waiting its turn
    fake_clock.advance(minutes=1)
    request = await attempts_made(client, slskd, 2)

    assert request["attempts"][0]["outcome"] == "waiting in the peer's queue for 10 minutes"
    assert stuck in slskd.cancelled
    assert not (folders["downloads"] / slskd.destinations[stuck]).exists()


async def test_a_transfer_stuck_midway_is_cancelled_and_its_partial_file_removed(
    client, queue, http_wire, slskd, supervisor, fake_clock, folders
):
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    stuck = latest(slskd)
    partial = folders["downloads"] / slskd.destinations[stuck]
    partial.mkdir()
    (partial / "01 - Take On Me.mp3").write_bytes(b"half a file")

    slskd.start(stuck, done=1_000_000)
    await in_section(client, "active", state="downloading")
    fake_clock.advance(minutes=9)
    # Bytes still arriving: the stuck timeout starts again.
    slskd.start(stuck, done=2_000_000)
    await until(
        lambda: _progress_is(client, 2_000_000 / FILE_SIZE),
    )
    fake_clock.advance(minutes=9)
    await in_section(client, "active", state="downloading")
    assert len(slskd.transfers) == 1

    fake_clock.advance(minutes=1)
    request = await attempts_made(client, slskd, 2)

    assert request["attempts"][0]["outcome"] == "no data arrived for 10 minutes"
    assert stuck in slskd.cancelled
    assert not partial.exists()


async def _progress_is(client, progress: float) -> bool:
    active = (await sections(client))["active"]
    return len(active) == 1 and active[0]["progress"] == pytest.approx(progress)


async def test_the_stuck_timeout_setting_is_used(
    client, queue, http_wire, slskd, supervisor, fake_clock
):
    await set_settings(client, stuck_timeout_minutes=1)
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")

    fake_clock.advance(minutes=1)
    request = await attempts_made(client, slskd, 2)

    assert request["attempts"][0]["outcome"] == "waiting in the peer's queue for a minute"


# --- Giving up ----------------------------------------------------------------------------------


async def test_the_fifth_stuck_transfer_fails_the_request(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    slskd.responses = many_peers(7)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)

    for count in range(1, 6):
        await stuck(client, http_wire, slskd, fake_clock, count)
    (failed,) = await in_section(client, "finished")

    assert failed["state"] == "failed"
    assert len(slskd.transfers) == 5
    assert len(failed["attempts"]) == 5
    assert len({a["peer"] for a in failed["attempts"]}) == 5
    last_peer = failed["attempts"][-1]["peer"]
    assert failed["error"] == (
        f"None of 5 Soulseek downloads worked out; the last, from {last_peer}: "
        "waiting in the peer's queue for 10 minutes. YouTube is turned off."
    )
    status = await discovery_shows(client, playlist_id, "failed")
    assert status["error"] == failed["error"]


async def test_running_out_of_files_before_five_fails_the_request(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)

    await attempts_made(client, slskd, 1)
    slskd.reject(latest(slskd))
    await attempts_made(client, slskd, 2)
    slskd.reject(latest(slskd))
    (failed,) = await in_section(client, "finished")

    # Turned down by the peer: quick, so no try used.
    assert failed["error"] == (
        "None of the 2 files asked for on Soulseek came through; the last, peer2: turned down "
        "by the peer. YouTube is turned off."
    )


async def test_one_failed_file_and_nothing_else_names_its_peer(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(1)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")

    slskd.reject(latest(slskd))
    (failed,) = await in_section(client, "finished")

    assert failed["error"] == (
        "The Soulseek download from peer1 didn't work out: turned down by the peer."
        " YouTube is turned off."
    )


# --- Trying again -------------------------------------------------------------------------------


async def fail_five(client, http_wire, slskd, fake_clock) -> dict:
    """Let five transfers in turn get stuck (five Soulseek tries); returns the failed request."""
    for count in range(1, 6):
        await stuck(client, http_wire, slskd, fake_clock, count)
    (failed,) = await in_section(client, "finished")
    return failed


async def test_try_again_on_the_page_skips_the_files_already_tried(
    client, queue, http_wire, slskd, supervisor, folders, soulseek_only, fake_clock
):
    slskd.responses = many_peers(7)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    failed = await fail_five(client, http_wire, slskd, fake_clock)
    tried = {a["peer"] for a in failed["attempts"]}

    response = await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    assert response.status_code == 204
    await run_jobs(queue)
    (again,) = await in_section(client, "active", state="queued-remote")

    assert again["id"] != failed["id"]
    assert again["attempt"]["peer"] not in tried
    await discovery_shows(client, playlist_id, "requested")
    slskd.finish(latest(slskd))
    await in_section(client, "finished", state="sent")
    await discovery_shows(client, playlist_id, "arrived")


async def test_try_again_with_every_file_tried_says_nothing_new_was_found(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(1)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.reject(latest(slskd))
    (failed,) = await in_section(client, "finished")

    await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    await run_jobs(queue)
    (again,) = await in_section(client, "finished")

    assert again["id"] != failed["id"]
    assert again["error"] == "Nothing new found on Soulseek. YouTube is turned off."
    assert len(slskd.transfers) == 1


async def test_try_again_right_as_the_request_fails_makes_a_new_request(
    client, queue, http_wire, slskd, supervisor, soulseek_only, monkeypatch
):
    slskd.responses = many_peers(1)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    real_record = download_requests.record_failure
    recorded_by = []

    async def the_supervisor_records_it_late(request_id, error):
        recorded_by.append(request_id)
        if len(recorded_by) == 1:  # the supervisor's: the page already shows the request failed
            await asyncio.Event().wait()
        await real_record(request_id, error)

    monkeypatch.setattr(download_requests, "record_failure", the_supervisor_records_it_late)
    slskd.reject(latest(slskd))
    (failed,) = await in_section(client, "finished")
    await until(lambda: recorded_by)

    response = await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    await run_jobs(queue)

    assert response.status_code == 204
    (again,) = await in_section(client, "finished")
    assert again["id"] != failed["id"]
    await discovery_shows(client, playlist_id, "failed")


async def test_try_again_from_a_library_row_skips_the_files_already_tried(
    client,
    queue,
    http_wire,
    slskd,
    supervisor,
    track,
    soulseek_only,
    fake_clock,
):
    slskd.responses = many_peers(7, lengths=False)
    track_id = await library_request(client, track)
    await run_jobs(queue)
    failed = await fail_five(client, http_wire, slskd, fake_clock)
    tried = {a["peer"] for a in failed["attempts"]}
    await library_shows(client, "failed")

    response = await client.post(f"/api/library/tracks/{track_id}/redownload")
    assert response.status_code == 200, response.text
    await run_jobs(queue)
    (again,) = await in_section(client, "active", state="queued-remote")

    assert again["attempt"]["peer"] not in tried
    assert again["attempts"][0]["peer"] == again["attempt"]["peer"]
    await library_shows(client, "requested")


async def test_a_request_tried_again_leaves_finished(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    slskd.responses = many_peers(7)
    await discovery_request(client, queue, http_wire, slskd)
    failed = await fail_five(client, http_wire, slskd, fake_clock)

    await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    await run_jobs(queue)
    (again,) = await in_section(client, "active", state="queued-remote")

    assert (await sections(client))["finished"] == []
    slskd.finish(latest(slskd))
    (done,) = await in_section(client, "finished")
    assert (done["id"], done["state"]) == (again["id"], "sent")


async def test_a_missing_track_requested_again_from_the_library_leaves_finished(
    client, queue, http_wire, slskd, supervisor, track, soulseek_only, fake_clock
):
    album_id = await missing_request(client, queue, http_wire, slskd, track, many_peers(7))
    failed = await fail_five(client, http_wire, slskd, fake_clock)
    assert failed["origin"] == "missing"
    await missing_shows(client, album_id, "failed")  # the Library offers it again

    await download_missing(client, queue, album_id)
    (again,) = await in_section(client, "active", state="queued-remote")

    assert again["id"] != failed["id"]
    assert (await sections(client))["finished"] == []


async def test_a_request_already_tried_again_cant_be_tried_again(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    slskd.responses = many_peers(7)
    await discovery_request(client, queue, http_wire, slskd)
    failed = await fail_five(client, http_wire, slskd, fake_clock)
    await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    await run_jobs(queue)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(latest(slskd))
    (sent,) = await in_section(client, "finished", state="sent")

    response = await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    await run_jobs(queue)

    assert response.status_code == 409
    assert response.json()["detail"] == "This download has already been tried again."
    body = await sections(client)
    assert body["active"] == body["queued"] == body["needs_you"] == []
    assert [r["id"] for r in body["finished"]] == [sent["id"]]


async def test_only_a_failed_request_can_be_tried_again(
    client, queue, http_wire, slskd, supervisor
):
    await discovery_request(client, queue, http_wire, slskd)
    (active,) = await in_section(client, "active", state="queued-remote")

    response = await client.post(f"/api/downloader/requests/{active['id']}/try-again")

    assert response.status_code == 409
    assert response.json()["detail"] == "Only a failed download can be tried again."
    missing = await client.post("/api/downloader/requests/999/try-again")
    assert missing.status_code == 404


# --- Settings -----------------------------------------------------------------------------------


async def test_the_settings_have_defaults_and_limits(client):
    response = await client.get("/api/downloader/settings")
    assert response.json() == {
        "downloads_at_once": 3,
        "stuck_timeout_minutes": 10,
        "youtube_option_count": 5,
        "source_order": ["soulseek", "youtube"],
        "youtube_cookies": False,
    }

    for values, message in [
        ({"downloads_at_once": 0}, "Downloads at once takes a whole number from 1 to 10."),
        ({"downloads_at_once": 11}, "Downloads at once takes a whole number from 1 to 10."),
        (
            {"stuck_timeout_minutes": 2.5},
            "Give up on a stuck download after takes a whole number from 1 to 120.",
        ),
        (
            {"downloads_at_once": 5, "stuck_timeout_minutes": 121},
            "Give up on a stuck download after takes a whole number from 1 to 120.",
        ),
    ]:
        response = await client.put("/api/downloader/settings", json=values)
        assert response.status_code == 400
        assert response.json()["detail"] == message

    # Not a number at all: the page never sends one, so the API's own validation answers.
    response = await client.put("/api/downloader/settings", json={"downloads_at_once": "many"})
    assert response.status_code == 422
    assert (await client.get("/api/downloader/settings")).json()["downloads_at_once"] == 3
    assert await set_settings(client, downloads_at_once=10, stuck_timeout_minutes=1) == {
        "downloads_at_once": 10,
        "stuck_timeout_minutes": 1,
        "youtube_option_count": 5,
        "source_order": ["soulseek", "youtube"],
        "youtube_cookies": False,
    }
    assert await set_settings(client, stuck_timeout_minutes=120) == {
        "downloads_at_once": 10,
        "stuck_timeout_minutes": 120,
        "youtube_option_count": 5,
        "source_order": ["soulseek", "youtube"],
        "youtube_cookies": False,
    }


async def test_raising_downloads_at_once_starts_a_waiting_request(
    client, queue, http_wire, slskd, supervisor
):
    await four_requests(client, queue, http_wire, slskd)
    await in_section(client, "active", count=3, state="queued-remote")

    await set_settings(client, downloads_at_once=4)

    active = await in_section(client, "active", count=4, state="queued-remote")
    assert {r["artist"] for r in active} == set(ARTISTS)


async def test_lowering_downloads_at_once_lets_running_ones_finish_but_starts_no_more(
    client, queue, http_wire, slskd, supervisor
):
    await four_requests(client, queue, http_wire, slskd)
    await in_section(client, "active", count=3, state="queued-remote")

    await set_settings(client, downloads_at_once=1)
    first, second, third = list(slskd.transfers)
    slskd.finish(first)
    await in_section(client, "finished")
    await in_section(client, "active", count=2)
    slskd.finish(second)
    await in_section(client, "finished", count=2)

    body = await sections(client)
    assert len(body["active"]) == 1
    assert len(body["queued"]) == 1

    slskd.finish(third)
    await in_section(client, "finished", count=3)
    (last,) = await in_section(client, "active", state="queued-remote")
    assert last["artist"] == "Hurts"
