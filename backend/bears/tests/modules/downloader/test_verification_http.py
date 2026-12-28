"""Every Soulseek file is checked by what it sounds like before it reaches the importer: a file
AcoustID recognises as the requested track is sent; one it hears as another recording, or doesn't
know, waits under Needs you (an Unverified download) while Bears tries the next file, until the
user Lets it through or Discards it. Without an AcoustID key nothing is checked.

slskd is the fake in `conftest.py`; fingerprinting is injected (`verification.set_fingerprinter`)
and AcoustID answers through `http_wire` from the recorded lookups."""

import asyncio
import logging
import threading

import httpx
import pytest

from bears.config import settings
from bears.core.library import download_requests
from bears.modules.downloader import store, verification
from bears.modules.downloader.supervisor import Supervisor
from bears.tests.http_wire import recorded
from bears.tests.modules.downloader.helpers import (
    A_HA,
    FIRST_FILE,
    attempts_made,
    discovery_request,
    discovery_status,
    in_section,
    latest,
    many_peers,
    renamed,
    sections,
    until,
)

ACOUSTID = "https://api.acoustid.org/v2/lookup"
# The recorded "Take On Me" lookup's best recording.
TAKE_ON_ME_MBID = "1002235f-43ec-4c1f-abdb-a7ecc9f90f44"
# The one file `many_peers` shares (BigBob22's, MP3 320); FIRST_FILE is the best of the
# recorded search.
PEERS_FILE = "01 - Take On Me.mp3"


class FakeAcoustid:
    """AcoustID answering each lookup with the next of `replies` (the last one again when they
    run out); `fingerprints` counts the files fingerprinted."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.lookups = 0
        self.fingerprinted: list[str] = []

    def fingerprint(self, path):
        self.fingerprinted.append(path.name)
        return 228, "AQAAfake"

    def handle(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(ACOUSTID), request.url
        assert request.url.params["fingerprint"] == "AQAAfake"
        name = self.replies[min(self.lookups, len(self.replies) - 1)]
        self.lookups += 1
        return httpx.Response(200, json=recorded(f"acoustid/{name}"))


@pytest.fixture
def acoustid(slskd, monkeypatch):
    """An AcoustID key set, and AcoustID hearing "Take On Me" unless a test says otherwise."""
    monkeypatch.setattr(settings, "acoustid_user_key", "testkey")
    fake = FakeAcoustid("lookup_take_on_me")
    verification.set_fingerprinter(fake.fingerprint)
    slskd.other = fake.handle
    yield fake
    verification.set_fingerprinter(None)


def verdicts(caplog) -> list[str]:
    """Bears' log lines for each file's Verification verdict."""
    return [r.getMessage() for r in caplog.records if r.name == verification.__name__]


def downloads(folders) -> list[str]:
    return sorted(p.name for p in folders["downloads"].rglob("*") if p.is_file())


def imported(folders) -> list[str]:
    return sorted(p.name for p in folders["import"].iterdir())


# --- Confirmed --------------------------------------------------------------------------------


async def test_a_file_heard_as_the_requested_recording_is_sent(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, caplog
):
    caplog.set_level(logging.INFO, logger=verification.__name__)
    # The artist doesn't match, so only the recording MBID can confirm it. (The peers' folders
    # name the artist, or Bears wouldn't pick their files.)
    slskd.responses = renamed(slskd.responses, A_HA, "Somebody Else")
    playlist_id = await discovery_request(
        client, queue, http_wire, slskd, artist="Somebody Else", mbid=TAKE_ON_ME_MBID
    )
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())

    (done,) = await in_section(client, "finished")
    assert done["state"] == "sent"
    assert acoustid.fingerprinted == [FIRST_FILE]
    assert imported(folders) == [FIRST_FILE]
    assert (await discovery_status(client, playlist_id))["status"] == "arrived"
    (verdict,) = verdicts(caplog)
    assert verdict.startswith(f"Verified {FIRST_FILE} as Somebody Else – Take On Me, recording ")
    assert f"by recording id: AcoustID's recording {TAKE_ON_ME_MBID} " in verdict


async def test_a_file_heard_as_the_same_artist_and_title_is_sent(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, caplog
):
    caplog.set_level(logging.INFO, logger=verification.__name__)
    # ListenBrainz spells a-ha with "-", MusicBrainz with "‐"; the MBIDs differ.
    await discovery_request(client, queue, http_wire, slskd, mbid="another-take-on-me")
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())

    (done,) = await in_section(client, "finished")
    assert done["state"] == "sent"
    assert imported(folders) == [FIRST_FILE]
    (verdict,) = verdicts(caplog)
    assert "recording another-take-on-me by artist and title: AcoustID's recording " in verdict


async def test_without_you_is_confirmed_by_artist_and_title_though_its_mbids_differ(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    """The user's case: the file's recording MBID isn't the one ListenBrainz has."""
    acoustid.replies = ["lookup_without_you"]
    slskd.responses = renamed(
        renamed(recorded("slskd/search_responses"), "Take On Me", "Without You"), A_HA, "Avicii"
    )
    await discovery_request(
        client,
        queue,
        http_wire,
        slskd,
        title="Without You",
        artist="Avicii",
        mbid="ad5ab5b6-0e7c-4d1d-9e8b-9b3a1e0c1d2e",
    )
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())

    (done,) = await in_section(client, "finished")
    assert done["state"] == "sent"
    assert imported(folders) == [FIRST_FILE.replace("Take On Me", "Without You")]


# --- Not confirmed ----------------------------------------------------------------------------


async def test_a_file_heard_as_another_recording_waits_under_needs_you_while_the_next_is_tried(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, caplog
):
    caplog.set_level(logging.INFO, logger=verification.__name__)
    acoustid.replies = ["lookup"]  # Nine Inch Nails, "999,999"
    slskd.responses = many_peers(3)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())

    request = await attempts_made(client, slskd, 2, section="needs_you")
    (unverified,) = request["unverified"]
    assert unverified["file"] == PEERS_FILE
    assert unverified["quality"] == "MP3 320"
    assert unverified["peer"] == request["attempts"][0]["peer"]
    assert unverified["reason"] == "another-recording"
    assert unverified["heard_as"] == "Nine Inch Nails – 999,999"
    assert request["attempts"][0]["outcome"] == "it sounds like “Nine Inch Nails – 999,999”"
    assert downloads(folders) == [PEERS_FILE]
    assert imported(folders) == []
    assert (await discovery_status(client, playlist_id))["status"] == "requested"
    assert (await client.get("/api/downloader/needs-you")).json() == {"count": 1}
    assert verdicts(caplog)[0].startswith(
        f"Not verified {PEERS_FILE} as a-ha – Take On Me, recording "
    )
    assert ": heard as Nine Inch Nails – 999,999 (recording " in verdicts(caplog)[0]


async def test_a_file_nobody_recognises_waits_under_needs_you(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    acoustid.replies = ["lookup_unknown"]
    slskd.responses = many_peers(3)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())

    request = await attempts_made(client, slskd, 2, section="needs_you")
    (unverified,) = request["unverified"]
    assert (unverified["reason"], unverified["heard_as"]) == ("unknown", None)
    assert request["attempts"][0]["outcome"] == "couldn't tell what song it is"


async def test_a_file_checked_with_a_refused_acoustid_key_waits_as_unknown(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, caplog
):
    refused = {"status": "error", "error": {"code": 6, "message": "invalid user API key"}}
    slskd.other = lambda _request: httpx.Response(400, json=refused)
    slskd.responses = many_peers(3)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())

    request = await attempts_made(client, slskd, 2, section="needs_you")
    (unverified,) = request["unverified"]
    assert (unverified["reason"], unverified["heard_as"]) == ("unknown", None)
    (warning,) = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert "error 6" in warning


async def test_without_an_acoustid_key_every_file_is_sent_unchecked(
    client, queue, http_wire, slskd, supervisor, folders
):
    fingerprinted = []
    verification.set_fingerprinter(lambda path: fingerprinted.append(path) or (1, "x"))
    try:
        await discovery_request(client, queue, http_wire, slskd)
        await in_section(client, "active", state="queued-remote")
        slskd.finish(slskd.only_transfer())
        (done,) = await in_section(client, "finished")
    finally:
        verification.set_fingerprinter(None)
    assert done["state"] == "sent"
    assert fingerprinted == []
    assert imported(folders) == [FIRST_FILE]


# --- Let through and Discard ------------------------------------------------------------------


async def unverified_then_trying(client, queue, http_wire, slskd, acoustid) -> dict:
    """A request (from Discovery) whose first file wasn't confirmed, now on its second attempt;
    its `playlist_id` is added."""
    acoustid.replies = ["lookup"]
    slskd.responses = many_peers(3)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())
    return await attempts_made(client, slskd, 2, section="needs_you") | {"playlist_id": playlist_id}


async def test_let_through_sends_the_file_and_stops_the_remaining_tries(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    second = latest(slskd)
    slskd.start(second, 1000)
    (unverified,) = request["unverified"]

    response = await client.post(
        f"/api/downloader/requests/{request['id']}/unverified/{unverified['id']}/let-through"
    )
    assert response.status_code == 204, response.text

    body = await sections(client)
    assert body["needs_you"] == []
    (done,) = body["finished"]
    assert done["state"] == "sent"
    assert done["unverified"] == []
    assert imported(folders) == [PEERS_FILE]
    await until(lambda: second in slskd.cancelled)
    await until(lambda: downloads(folders) == [])
    assert (await client.get("/api/downloader/needs-you")).json() == {"count": 0}
    assert (await discovery_status(client, request["playlist_id"]))["status"] == "arrived"


async def test_discard_deletes_the_file_at_once_and_the_tries_go_on(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    (unverified,) = request["unverified"]

    response = await client.post(
        f"/api/downloader/requests/{request['id']}/unverified/{unverified['id']}/discard"
    )
    assert response.status_code == 204, response.text

    assert downloads(folders) == []
    (active,) = (await sections(client))["active"]
    assert active["unverified"] == []
    assert len(slskd.transfers) == 2
    assert slskd.cancelled == []


async def test_let_through_and_discard_of_a_gone_file_say_so(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    base = f"/api/downloader/requests/{request['id']}/unverified"

    assert (await client.post(f"{base}/999/let-through")).status_code == 404
    assert (await client.post(f"{base}/999/discard")).status_code == 404


# --- Leftovers ---------------------------------------------------------------------------------


async def test_a_confirmed_file_later_deletes_the_leftover_unverified_downloads(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    acoustid.replies = ["lookup_take_on_me"]
    acoustid.lookups = 0
    slskd.finish(latest(slskd))

    (done,) = await in_section(client, "finished")
    assert done["state"] == "sent"
    assert done["id"] == request["id"]
    assert done["unverified"] == []
    assert imported(folders) == [PEERS_FILE]
    assert downloads(folders) == []


async def test_cancelling_deletes_the_leftover_unverified_downloads(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)

    response = await client.post(f"/api/downloader/requests/{request['id']}/cancel")
    assert response.status_code == 204

    assert downloads(folders) == []
    (done,) = await in_section(client, "finished", state="cancelled")
    assert done["unverified"] == []


def hold_fingerprinting(acoustid) -> threading.Event:
    """Files wait to be fingerprinted until the returned event is set."""
    held = threading.Event()
    verification.set_fingerprinter(lambda path: held.wait(5) and acoustid.fingerprint(path))
    return held


async def test_cancel_while_a_file_is_being_checked_leaves_nothing_behind(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    held = hold_fingerprinting(acoustid)
    slskd.finish(latest(slskd))
    await in_section(client, "needs_you", state="verifying")

    response = await client.post(f"/api/downloader/requests/{request['id']}/cancel")
    assert response.status_code == 204
    held.set()

    await until(lambda: acoustid.fingerprinted == [PEERS_FILE, PEERS_FILE])
    await until(lambda: downloads(folders) == [])
    (done,) = await in_section(client, "finished", state="cancelled")
    assert done["unverified"] == []


async def test_let_through_while_another_file_is_being_checked_leaves_nothing_behind(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    held = hold_fingerprinting(acoustid)
    slskd.finish(latest(slskd))
    await in_section(client, "needs_you", state="verifying")
    (unverified,) = request["unverified"]

    response = await client.post(
        f"/api/downloader/requests/{request['id']}/unverified/{unverified['id']}/let-through"
    )
    assert response.status_code == 204, response.text
    held.set()

    await until(lambda: acoustid.fingerprinted == [PEERS_FILE, PEERS_FILE])
    await until(lambda: downloads(folders) == [])
    (done,) = await in_section(client, "finished", state="sent")
    assert done["unverified"] == []
    assert imported(folders) == [PEERS_FILE]


async def test_let_through_while_a_confirmed_file_is_being_sent_sends_only_one(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, monkeypatch
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    real_arrival = download_requests.record_arrival
    sending, go_on = asyncio.Event(), asyncio.Event()
    calls = 0

    async def the_first_waits(request_id, path):
        nonlocal calls
        calls += 1
        if calls == 1:  # the supervisor, sending the file confirmed just now
            sending.set()
            await go_on.wait()
        return await real_arrival(request_id, path)

    monkeypatch.setattr(download_requests, "record_arrival", the_first_waits)
    acoustid.replies = ["lookup_take_on_me"]
    acoustid.lookups = 0
    slskd.finish(latest(slskd))
    await until(sending.is_set)
    (unverified,) = request["unverified"]

    response = await client.post(
        f"/api/downloader/requests/{request['id']}/unverified/{unverified['id']}/let-through"
    )
    assert response.status_code == 204, response.text
    go_on.set()

    await until(lambda: downloads(folders) == [])
    (done,) = await in_section(client, "finished", state="sent")
    assert imported(folders) == [PEERS_FILE]


async def test_a_stop_right_after_a_file_was_kept_doesnt_keep_it_twice(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, monkeypatch
):
    acoustid.replies = ["lookup"]  # another recording, every time
    slskd.responses = many_peers(3)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    real_update = store.update_attempt

    async def the_app_stops_before_the_outcome(attempt_id, **values):
        if str(values.get("outcome")).startswith("it sounds like"):
            await asyncio.Event().wait()  # never returns: the supervisor is stopped here
        await real_update(attempt_id, **values)

    monkeypatch.setattr(store, "update_attempt", the_app_stops_before_the_outcome)
    slskd.finish(slskd.only_transfer())
    await in_section(client, "needs_you")  # the file waits as an Unverified download
    await supervisor.stop()
    monkeypatch.setattr(store, "update_attempt", real_update)

    restarted = Supervisor()
    restarted.start()
    try:
        request = await attempts_made(client, slskd, 2, section="needs_you")
    finally:
        await restarted.stop()

    assert len(request["unverified"]) == 1
    assert request["attempts"][0]["outcome"] == "it sounds like “Nine Inch Nails – 999,999”"


async def test_a_failure_deletes_the_leftover_unverified_downloads(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    await unverified_then_trying(client, queue, http_wire, slskd, acoustid)

    def broken(request: httpx.Request) -> bool:
        raise RuntimeError("a bug")  # anything but slskd going away (that only moves on)

    slskd.unreachable = broken

    (done,) = await in_section(client, "finished", state="failed")
    assert done["error"] == "Something went wrong while downloading."
    assert done["unverified"] == []
    assert downloads(folders) == []


# --- Running out --------------------------------------------------------------------------------


async def test_running_out_with_unverified_downloads_waits_and_the_last_discard_fails_it(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, soulseek_only
):
    acoustid.replies = ["lookup", "lookup_unknown"]
    slskd.responses = many_peers(2)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())
    await attempts_made(client, slskd, 2, section="needs_you")
    slskd.finish(latest(slskd))

    async def ran_out():
        (found,) = (await sections(client))["needs_you"]
        return found if found["state"] == "ran-out" and len(found["unverified"]) == 2 else None

    request = await until(ran_out)
    assert (await discovery_status(client, playlist_id))["status"] == "requested"
    assert (await client.get("/api/downloader/needs-you")).json() == {"count": 1}
    first, second = request["unverified"]

    base = f"/api/downloader/requests/{request['id']}/unverified"
    assert (await client.post(f"{base}/{first['id']}/discard")).status_code == 204
    assert len((await sections(client))["needs_you"]) == 1
    assert (await client.post(f"{base}/{second['id']}/discard")).status_code == 204

    (done,) = (await sections(client))["finished"]
    assert done["state"] == "failed"
    assert done["error"].startswith("None of 2 Soulseek downloads worked out")
    assert downloads(folders) == []
    assert (await discovery_status(client, playlist_id))["status"] == "failed"


async def test_a_request_that_ran_out_can_still_let_one_through(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, soulseek_only
):
    acoustid.replies = ["lookup"]
    slskd.responses = many_peers(1)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())
    (request,) = await in_section(client, "needs_you", state="ran-out")
    (unverified,) = request["unverified"]

    response = await client.post(
        f"/api/downloader/requests/{request['id']}/unverified/{unverified['id']}/let-through"
    )
    assert response.status_code == 204

    (done,) = (await sections(client))["finished"]
    assert done["state"] == "sent"
    assert imported(folders) == [PEERS_FILE]
    assert (await discovery_status(client, playlist_id))["status"] == "arrived"


async def test_with_youtube_next_unverified_downloads_wait_beside_the_youtube_options(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, youtube
):
    # The default order: Soulseek runs out, then the request waits for a pick (never ran-out),
    # the Unverified download still listed beside the options.
    acoustid.replies = ["lookup"]
    slskd.responses = many_peers(1)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())

    (request,) = await in_section(client, "needs_you", state="waiting-for-pick")
    assert request["source"] == "youtube"
    assert len(request["youtube_options"]) == 5
    assert len(request["unverified"]) == 1
    assert (await discovery_status(client, playlist_id))["status"] == "waiting"
    assert (await client.get("/api/downloader/needs-you")).json() == {"count": 1}


async def two_unverified_then_waiting(client, queue, http_wire, slskd, acoustid) -> dict:
    """A request (from Discovery) whose two Soulseek files weren't confirmed, now waiting for a
    pick beside them; its `playlist_id` is added."""
    acoustid.replies = ["lookup", "lookup_unknown"]
    slskd.responses = many_peers(2)
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(slskd.only_transfer())
    await attempts_made(client, slskd, 2, section="needs_you")
    slskd.finish(latest(slskd))

    async def waiting():
        (found,) = (await sections(client))["needs_you"]
        ready = found["state"] == "waiting-for-pick" and len(found["unverified"]) == 2
        return found if ready else None

    return await until(waiting) | {"playlist_id": playlist_id}


async def test_letting_one_through_ends_a_request_waiting_for_a_pick(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, youtube
):
    request = await two_unverified_then_waiting(client, queue, http_wire, slskd, acoustid)
    first, _ = request["unverified"]

    response = await client.post(
        f"/api/downloader/requests/{request['id']}/unverified/{first['id']}/let-through"
    )
    assert response.status_code == 204, response.text

    body = await sections(client)
    assert body["needs_you"] == []
    (done,) = body["finished"]
    assert (done["state"], done["unverified"]) == ("sent", [])
    assert imported(folders) == [PEERS_FILE]
    assert downloads(folders) == []
    assert youtube.fetched == []
    assert (await discovery_status(client, request["playlist_id"]))["status"] == "arrived"


async def test_picking_a_video_ends_the_request_and_deletes_its_unverified_downloads(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, youtube
):
    request = await two_unverified_then_waiting(client, queue, http_wire, slskd, acoustid)

    response = await client.post(
        f"/api/downloader/requests/{request['id']}/pick", json={"option_id": "musicB"}
    )
    assert response.status_code == 204, response.text

    (done,) = await in_section(client, "finished", state="sent")
    assert done["unverified"] == []
    assert imported(folders) == ["musicB.opus"]
    assert downloads(folders) == []
    assert (await discovery_status(client, request["playlist_id"]))["status"] == "arrived"


async def test_discarding_every_unverified_download_keeps_the_request_waiting_for_a_pick(
    client, queue, http_wire, slskd, supervisor, folders, acoustid, youtube
):
    request = await two_unverified_then_waiting(client, queue, http_wire, slskd, acoustid)

    base = f"/api/downloader/requests/{request['id']}/unverified"
    for unverified in request["unverified"]:
        assert (await client.post(f"{base}/{unverified['id']}/discard")).status_code == 204

    (still,) = (await sections(client))["needs_you"]
    assert (still["state"], still["unverified"]) == ("waiting-for-pick", [])
    assert still["youtube_options"] == request["youtube_options"]
    assert downloads(folders) == []
    assert (await discovery_status(client, request["playlist_id"]))["status"] == "waiting"
    assert (await client.get("/api/downloader/needs-you")).json() == {"count": 1}


# --- Listening to an Unverified download ------------------------------------------------------


async def test_an_unverified_download_streams_with_range_support(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    (unverified,) = request["unverified"]
    (path,) = folders["downloads"].rglob(PEERS_FILE)
    url = f"/api/downloader/requests/{request['id']}/unverified/{unverified['id']}/audio"

    whole = await client.get(url)
    assert whole.status_code == 200, whole.text
    assert whole.headers["accept-ranges"] == "bytes"
    assert whole.headers["content-type"] == "audio/mpeg"
    assert whole.content == path.read_bytes()

    part = await client.get(url, headers={"Range": "bytes=1-3"})
    assert part.status_code == 206
    assert part.content == path.read_bytes()[1:4]


async def test_only_a_requests_own_unverified_download_on_disk_streams(
    client, queue, http_wire, slskd, supervisor, folders, acoustid
):
    request = await unverified_then_trying(client, queue, http_wire, slskd, acoustid)
    (unverified,) = request["unverified"]
    base = f"/api/downloader/requests/{request['id']}/unverified"

    assert (await client.get(f"{base}/999/audio")).status_code == 404
    other = f"/api/downloader/requests/{request['id'] + 1}/unverified/{unverified['id']}/audio"
    assert (await client.get(other)).status_code == 404
    (path,) = folders["downloads"].rglob(PEERS_FILE)
    path.unlink()
    assert (await client.get(f"{base}/{unverified['id']}/audio")).status_code == 404
