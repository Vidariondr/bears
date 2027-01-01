"""A stop between slskd taking a download and Bears storing its transfer id (issue #31): after the
restart Bears works out what slskd already has before asking the peer again. A file already in
the attempt's folder is the download; an open transfer from that peer of that file is picked up;
only otherwise is the peer asked again. slskd answering an ask with "Skipped: Already in
progress" (as 0.26.2 does) picks up the open transfer too, or fails the attempt saying so.

slskd is the fake in `conftest.py`, answering as the recordings in `fixtures/http/slskd/` show."""

import asyncio

import pytest

from bears.modules.downloader import store
from bears.modules.downloader.models import QUEUED, SENT, DownloaderAttempt, DownloaderRequest
from bears.modules.downloader.supervisor import Supervisor
from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import run_jobs
from bears.tests.modules.downloader.helpers import (
    FIRST_FILE,
    FIRST_PEER,
    attempts_made,
    discovery_request,
    in_section,
    library_request,
    many_peers,
    sections,
    until,
    without_lengths,
)

# FIRST_FILE as its peer shares it.
FIRST_FILE_PATH = r"media\Music\Library\A-Ha\Hunting High And Low\1 - Take On Me.flac"


@pytest.fixture
async def restart(supervisor, monkeypatch):
    """`await restart(meanwhile)`: stops the app once slskd has taken the download but before its
    transfer id is stored, runs `meanwhile` (what slskd did while Bears was stopped), and starts
    the app again (until the test ends)."""
    real_update = store.update_attempt
    asked = asyncio.Event()
    running = [supervisor]

    async def the_app_stops_before_storing(attempt_id, **values):
        if "transfer_id" in values and len(running) == 1:
            asked.set()
            await asyncio.Event().wait()  # never returns: the supervisor is stopped here
        await real_update(attempt_id, **values)

    monkeypatch.setattr(store, "update_attempt", the_app_stops_before_storing)

    async def _restart(meanwhile=lambda: None) -> None:
        await until(asked.is_set)
        await running[-1].stop()
        meanwhile()
        running.append(Supervisor())
        running[-1].start()

    yield _restart
    await running[-1].stop()


def peer_lists(http_wire) -> int:
    """How many times Bears read a peer's downloads list from slskd."""
    return sum(
        1
        for r in http_wire.requests
        if r.method == "GET"
        and r.url.path.startswith("/api/v0/transfers/downloads/")
        and r.url.path.count("/") == 5
    )


# --- Resumed without a transfer id ------------------------------------------------------------


async def test_a_file_that_finished_meanwhile_is_sent_without_asking_again(
    client, queue, http_wire, slskd, restart, folders
):
    await discovery_request(client, queue, http_wire, slskd)

    await restart(lambda: slskd.finish(slskd.only_transfer()))
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert (folders["import"] / FIRST_FILE).is_file()
    assert slskd.asks == 1


async def test_an_open_transfer_is_picked_up_and_its_id_kept(
    client, queue, http_wire, slskd, restart, folders
):
    await discovery_request(client, queue, http_wire, slskd)
    await restart()
    first = slskd.only_transfer()
    slskd.start(first, done=1000)
    await in_section(client, "active", state="downloading")

    # Picked up for good: another restart watches it by its id, without looking for it again.
    await restart()
    slskd.finish(first)
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert (folders["import"] / FIRST_FILE).is_file()
    assert slskd.asks == 1
    assert list(slskd.transfers) == [first]
    assert slskd.cancelled == []
    assert peer_lists(http_wire) == 1


async def test_of_two_open_transfers_the_newest_asked_for_is_picked_up(
    client, queue, http_wire, slskd, restart, folders
):
    await discovery_request(client, queue, http_wire, slskd)

    def asked_twice():
        first = slskd.transfers[slskd.only_transfer()]
        # A whole second has no fraction, so as text it sorts after a later time in that second.
        first["requestedAt"] = "2026-12-31T10:00:00Z"
        slskd.holds(first["username"], first["filename"], "bears-1-1",
                    requestedAt="2026-12-31T10:00:00.5Z")  # fmt: skip

    await restart(asked_twice)
    slskd.start("transfer-2", done=1000)
    await in_section(client, "active", state="downloading")
    slskd.finish("transfer-2")
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert slskd.asks == 1


async def test_a_transfer_another_attempt_watches_isnt_picked_up_and_the_attempt_fails(
    client, queue, http_wire, slskd, restart, session_maker
):
    """The peer asked again, slskd turns it down as already on its way (that same transfer), so
    the attempt fails saying so and the request moves on, leaving the transfer running."""
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await until(lambda: slskd.transfers)
    async with session_maker() as session:
        other = DownloaderRequest(
            download_request_id=99, artist="a-ha", title="Take On Me", origin="discovery",
            state=SENT, created_at=store.now(), updated_at=store.now(),
        )  # fmt: skip
        session.add(other)
        await session.flush()
        session.add(
            DownloaderAttempt(
                request_id=other.id, source="soulseek", peer="peer1", file="x",
                transfer_id=slskd.only_transfer(), created_at=store.now(),
            )
        )  # fmt: skip
        await session.commit()

    await restart()
    request = await attempts_made(client, slskd, 2)

    assert request["attempts"][0]["outcome"] == "the file is already downloading from peer1"
    assert slskd.cancelled == []
    assert slskd.transfers["transfer-1"]["state"] == "Queued, Remotely"
    assert slskd.asks == 3


def other_peer(slskd):
    slskd.transfers[slskd.only_transfer()]["username"] = "someone-else"


def other_file(slskd):
    transfer = slskd.transfers[slskd.only_transfer()]
    transfer["filename"] = transfer["filename"].replace("1 - Take On Me", "2 - Train of Thought")


def removed(slskd):
    slskd.transfers[slskd.only_transfer()]["removed"] = True


@pytest.mark.parametrize("meanwhile", [other_peer, other_file, removed])
async def test_a_transfer_of_something_else_isnt_picked_up_and_the_peer_is_asked_again(
    client, queue, http_wire, slskd, restart, folders, meanwhile
):
    await discovery_request(client, queue, http_wire, slskd)
    await restart(lambda: meanwhile(slskd))
    await until(lambda: len(slskd.transfers) == 2)

    slskd.finish("transfer-2")
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert [a["outcome"] for a in done["attempts"]] == [None]
    assert slskd.asks == 2
    assert slskd.cancelled == []


@pytest.mark.parametrize("state", ["Completed, Errored", "Completed, Cancelled"])
async def test_a_transfer_that_ended_isnt_picked_up_and_the_peer_is_asked_again(
    client, queue, http_wire, slskd, restart, state
):
    await discovery_request(client, queue, http_wire, slskd)
    await restart(lambda: slskd.transfers[slskd.only_transfer()].update(state=state))
    await until(lambda: len(slskd.transfers) == 2)

    slskd.finish("transfer-2")
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert slskd.asks == 2


async def test_a_file_that_finished_somewhere_else_isnt_picked_up(
    client, queue, http_wire, slskd, restart, folders
):
    """slskd says it finished, but the file isn't in the attempt's folder: the peer is asked
    again, and turns down a file it already sent (as recorded)."""
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)

    def finished_elsewhere():
        first = slskd.only_transfer()
        slskd.destinations[first] = "elsewhere"
        slskd.finish(first)

    await restart(finished_elsewhere)
    request = await attempts_made(client, slskd, 2, transfers=3)

    assert request["attempts"][0]["outcome"] == "turned down by the peer"
    assert slskd.transfers["transfer-1"]["removed"] is True
    assert slskd.asks == 3


async def test_with_nothing_in_slskd_the_peer_is_asked_again_once(
    client, queue, http_wire, slskd, restart
):
    await discovery_request(client, queue, http_wire, slskd)
    await restart(slskd.transfers.clear)  # slskd restarted too, and forgot it
    await until(lambda: len(slskd.transfers) == 1)

    slskd.finish(slskd.only_transfer())
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert slskd.asks == 2
    assert peer_lists(http_wire) == 1


# --- slskd answering "Already in progress" ----------------------------------------------------


async def test_an_ask_already_in_progress_picks_up_the_open_transfer(
    client, queue, http_wire, slskd, supervisor, folders
):
    # A transfer slskd still has into this attempt's folder (the first attempt of the first
    # request), from before: the ask is skipped, and that transfer is the download.
    left = slskd.holds(FIRST_PEER, FIRST_FILE_PATH, "bears-1-1")
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    slskd.finish(left)
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert (folders["import"] / FIRST_FILE).is_file()
    assert list(slskd.transfers) == [left]
    assert slskd.asks == 1


async def test_an_ask_already_in_progress_for_another_download_fails_without_cancelling_it(
    client, queue, http_wire, slskd, supervisor, track
):
    # The same file for two requests (a Playlist track and its Library copy's redownload).
    slskd.responses = without_lengths(recorded("slskd/search_responses"))
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    first = slskd.only_transfer()

    await library_request(client, track)
    await run_jobs(queue)

    async def second_moved_on():
        found = (await sections(client))["active"]
        return next(
            (r for r in found if r["origin"] == "redownload" and len(r["attempts"]) == 2), None
        )

    second = await until(second_moved_on)
    assert second["attempts"][0]["peer"] == FIRST_PEER
    assert second["attempts"][0]["outcome"] == (
        f"the file is already downloading from {FIRST_PEER}"
    )
    assert slskd.cancelled == []
    assert slskd.transfers[first]["state"] == "Queued, Remotely"


async def test_slskd_forgetting_a_stored_transfer_asks_the_peer_again_once(
    client, queue, http_wire, slskd, supervisor
):
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")

    await supervisor.stop()
    slskd.transfers.clear()  # slskd restarted meanwhile
    restarted = Supervisor()
    restarted.start()
    try:
        await until(lambda: len(slskd.transfers) == 1)
        slskd.finish(slskd.only_transfer())
        (done,) = await in_section(client, "finished")
    finally:
        await restarted.stop()

    assert done["state"] == "sent"
    assert slskd.asks == 2
    assert peer_lists(http_wire) == 0


# --- One transfer, one attempt ------------------------------------------------------------------


async def test_two_attempts_taking_one_transfer_at_once_only_one_gets_it(session_maker):
    async with session_maker() as session:
        row = DownloaderRequest(
            download_request_id=1, artist="a-ha", title="Take On Me", origin="discovery",
            state=QUEUED, created_at=store.now(), updated_at=store.now(),
        )  # fmt: skip
        session.add(row)
        await session.commit()
    first, second = [
        await store.add_attempt(row.id, source="soulseek", peer=FIRST_PEER, file=FIRST_FILE_PATH)
        for _ in range(2)
    ]

    won = await asyncio.gather(
        store.watch_transfer(first.id, "transfer-1"), store.watch_transfer(second.id, "transfer-1")
    )

    assert sorted(won) == [False, True]
    assert [a.transfer_id for a in await store.attempts(row.id)].count("transfer-1") == 1
