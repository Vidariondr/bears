"""Which Soulseek asks use up one of a request's 5 tries (issue #46): only a slow failure (stuck,
or waiting in the peer's queue for the stuck timeout) or a file that doesn't pan out once it's
there (Verification didn't confirm it, or it isn't where slskd finished it). Peers that never
answered and quick refusals don't, up to 20 files asked per request; a peer that didn't answer
in time is asked once more, after every other file.

slskd is the fake in `conftest.py`; the clock stands still until a test moves it on."""

from bears.modules.downloader.supervisor import Supervisor
from bears.tests.modules.discovery.helpers import run_jobs
from bears.tests.modules.downloader.helpers import (
    attempts_made,
    discovery_request,
    in_section,
    latest,
    many_peers,
    sections,
    stuck,
    until,
)

DIDNT_ANSWER = "didn't answer in time"


async def test_peers_that_didnt_answer_in_time_use_no_try(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(7)
    slskd.not_answering = {f"peer{n}": 1 for n in range(1, 7)}
    await discovery_request(client, queue, http_wire, slskd)

    request = await attempts_made(client, slskd, 7, transfers=1)
    slskd.finish(latest(slskd))
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert [a["outcome"] for a in request["attempts"][:6]] == [
        f"peer{n} {DIDNT_ANSWER}" for n in range(1, 7)
    ]
    assert request["attempt"]["peer"] == "peer7"


# Five stuck transfers ending Soulseek: `test_the_fifth_stuck_transfer_fails_the_request`.


async def test_twenty_quick_failures_end_soulseek_without_a_try_used(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(25)
    slskd.offline = {f"peer{n}" for n in range(1, 26)}
    await discovery_request(client, queue, http_wire, slskd)

    (failed,) = await in_section(client, "finished")

    assert slskd.asks == 20
    assert len(failed["attempts"]) == 20
    assert failed["error"] == (
        "None of the 20 files asked for on Soulseek came through; the last, peer20: isn't "
        "online. YouTube is turned off."
    )


async def test_a_peer_that_didnt_answer_in_time_is_asked_again_after_every_other_file(
    client, queue, http_wire, slskd, supervisor, soulseek_only, folders
):
    slskd.responses = many_peers(4)
    slskd.not_answering = {"peer1": 1}
    slskd.offline = {"peer2"}
    await discovery_request(client, queue, http_wire, slskd)

    await attempts_made(client, slskd, 3, transfers=1)
    slskd.reject(latest(slskd))
    await attempts_made(client, slskd, 4, transfers=2)
    slskd.reject(latest(slskd))
    request = await attempts_made(client, slskd, 5, transfers=3)
    slskd.finish(latest(slskd))
    (done,) = await in_section(client, "finished")

    assert done["state"] == "sent"
    assert [a["peer"] for a in request["attempts"]] == ["peer1", "peer2", "peer3", "peer4", "peer1"]
    assert request["attempts"][0]["outcome"] == f"peer1 {DIDNT_ANSWER}"
    assert request["attempts"][1]["outcome"] == "peer2 isn't online"  # and not asked again
    assert (folders["import"] / "01 - Take On Me.mp3").is_file()


async def test_the_ran_out_message_counts_the_tries_and_the_other_files_asked(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    slskd.responses = many_peers(3)
    slskd.not_answering = {"peer1": 2}  # asked again at the end, and still no answer
    slskd.offline = {"peer2"}
    await discovery_request(client, queue, http_wire, slskd)

    await stuck(client, http_wire, slskd, fake_clock, 3, transfers=1)
    (failed,) = await in_section(client, "finished")

    assert [a["peer"] for a in failed["attempts"]] == ["peer1", "peer2", "peer3", "peer1"]
    assert failed["error"] == (
        "The Soulseek download from peer3 didn't work out: waiting in the peer's queue for 10 "
        "minutes (and 2 other files asked for). YouTube is turned off."
    )


async def test_the_ran_out_message_with_no_tries_names_the_last_peer_once(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(2)
    slskd.not_answering = {"peer1": 2, "peer2": 2}
    await discovery_request(client, queue, http_wire, slskd)

    (failed,) = await in_section(client, "finished")

    assert [a["peer"] for a in failed["attempts"]] == ["peer1", "peer2", "peer1", "peer2"]
    assert failed["error"] == (
        "None of the 2 files asked for on Soulseek came through; the last, peer2: didn't answer "
        "in time. YouTube is turned off."
    )


async def test_a_restart_keeps_the_tries_used(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    slskd.responses = many_peers(8)
    slskd.offline = {"peer1"}
    await discovery_request(client, queue, http_wire, slskd)
    for count in range(2, 6):
        await stuck(client, http_wire, slskd, fake_clock, count, transfers=count - 1)
    await attempts_made(client, slskd, 6, transfers=5)

    await supervisor.stop()
    restarted = Supervisor()
    restarted.start()
    try:
        # The stuck timeout counts from the pick-up after the restart: moved on until it's over.
        async def stuck_again():
            fake_clock.advance(minutes=10)
            return (await sections(client))["finished"]

        (failed,) = await until(stuck_again)
    finally:
        await restarted.stop()

    assert len(slskd.transfers) == 5
    assert failed["error"] == (
        "None of 5 Soulseek downloads worked out; the last, from peer6: waiting in the peer's "
        "queue for 10 minutes (and 1 other file asked for). YouTube is turned off."
    )


async def test_a_restart_keeps_the_files_asked(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(21)
    slskd.offline = {f"peer{n}" for n in range(1, 20)}
    await discovery_request(client, queue, http_wire, slskd)
    await attempts_made(client, slskd, 20, transfers=1)

    await supervisor.stop()
    transfer = f"/{latest(slskd)}"
    asked_before = len(http_wire.requests)
    restarted = Supervisor()
    restarted.start()
    try:
        # Turned down once the restarted step follows the transfer again (turned down before it
        # picks it up, the open transfer would be gone and peer20 asked once more).
        await until(
            lambda: any(
                r.method == "GET" and r.url.path.endswith(transfer)
                for r in http_wire.requests[asked_before:]
            )
        )
        slskd.reject(latest(slskd))
        (failed,) = await in_section(client, "finished")
    finally:
        await restarted.stop()

    assert slskd.asks == 20  # peer21 never asked
    assert failed["error"] == (
        "None of the 20 files asked for on Soulseek came through; the last, peer20: turned down "
        "by the peer. YouTube is turned off."
    )


async def test_try_again_asks_only_new_files_with_fresh_limits(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = many_peers(22)
    slskd.not_answering = {"peer1": 99}
    slskd.offline = {f"peer{n}" for n in range(2, 23)}
    await discovery_request(client, queue, http_wire, slskd)
    (failed,) = await in_section(client, "finished")
    assert len(failed["attempts"]) == 20  # peer1 not asked again: the 20 were used up

    response = await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    assert response.status_code == 204
    await run_jobs(queue)
    (again,) = await in_section(client, "finished")

    assert again["id"] != failed["id"]
    assert [a["peer"] for a in again["attempts"]] == ["peer21", "peer22"]
    assert again["error"] == (
        "None of the 2 files asked for on Soulseek came through; the last, peer22: isn't "
        "online. YouTube is turned off."
    )
