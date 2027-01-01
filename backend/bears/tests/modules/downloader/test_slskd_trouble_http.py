"""slskd trouble (slskd slow, unreachable, or not logged in to Soulseek) during the Soulseek step:
Bears checks slskd's server state every few seconds for up to about a minute, then carries on
where it was (nothing counted against a peer) or gives Soulseek up (issue #51).

slskd is the fake in `conftest.py`; the fake clock moves on only when a test moves it, here on
each server-state check (`on_server_check`), the way the checks' pauses would."""

import httpx

from bears.tests.http_wire import recorded
from bears.tests.modules.downloader.helpers import (
    FIRST_FILE,
    FIRST_PEER,
    attempts_made,
    discovery_request,
    in_section,
    many_peers,
    set_settings,
    until,
)

OUT_OF_REACH = "Couldn't reach Soulseek (see Settings). YouTube is turned off."


def checks_take_5_s(slskd, fake_clock, then=None, after: int = 0):
    """Each server-state check moves the fake clock on 5 s; `then()` runs on check `after`."""

    def check():
        fake_clock.advance(seconds=5)
        if then is not None and slskd.server_checks == after:
            then()

    slskd.on_server_check = check


def times_out(slskd, path_end: str, times: int = 1):
    """The first `times` requests whose path ends with `path_end` time out."""
    left = [times]

    def intercept(request: httpx.Request):
        if request.url.path.endswith(path_end) and left[0] > 0:
            left[0] -= 1
            raise httpx.ReadTimeout("", request=request)
        return None

    slskd.intercept = intercept


# --- Searching ----------------------------------------------------------------------------------


async def test_a_responses_fetch_that_times_out_once_still_gives_the_search_candidates(
    client, queue, http_wire, slskd, supervisor, soulseek_only, caplog
):
    times_out(slskd, "/responses")
    await discovery_request(client, queue, http_wire, slskd)

    (active,) = await in_section(client, "active", state="queued-remote")

    assert active["attempt"]["file"] == FIRST_FILE
    fetches = [r for r in http_wire.requests if r.url.path.endswith("/responses")]
    assert len(fetches) == 2
    assert all(r.extensions["timeout"]["read"] == 30 for r in fetches)
    assert slskd.searches == ["a-ha Take On Me"]
    # The log names the call that timed out (host and path).
    assert "ReadTimeout from slskd.test/api/v0/searches/0/responses" in caplog.text


async def test_a_status_poll_that_times_out_doesnt_end_the_search(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    times_out(slskd, "/api/v0/searches/0", times=3)
    await discovery_request(client, queue, http_wire, slskd)

    (active,) = await in_section(client, "active", state="queued-remote")

    assert active["attempt"]["file"] == FIRST_FILE
    assert slskd.searches == ["a-ha Take On Me"]
    assert slskd.server_checks == 0


async def test_slskd_not_answering_for_longer_than_the_wait_gives_soulseek_up(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    began = fake_clock.time
    checks_take_5_s(slskd, fake_clock)
    slskd.unreachable = lambda request: True
    await discovery_request(client, queue, http_wire, slskd)

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == OUT_OF_REACH
    assert failed["attempts"] == []
    assert (fake_clock.time - began).total_seconds() == 60
    assert slskd.server_checks == 12


async def test_a_search_refused_while_slskd_is_logged_out_runs_again_once_it_is_back(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    slskd.logged_in = False
    checks_take_5_s(slskd, fake_clock, then=lambda: setattr(slskd, "logged_in", True), after=3)
    await discovery_request(client, queue, http_wire, slskd)

    (active,) = await in_section(client, "active", state="queued-remote")

    assert active["attempt"]["peer"] == FIRST_PEER
    assert slskd.searches == ["a-ha Take On Me"]  # the refused one isn't a search slskd made
    assert active["attempts"][0]["outcome"] is None


async def test_no_responses_while_slskd_is_logged_out_waits_and_searches_again(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    # slskd logs out right after the search starts: the search ends at once, with no responses.
    slskd.lapse_during_search = True
    checks_take_5_s(slskd, fake_clock, then=lambda: setattr(slskd, "logged_in", True), after=3)
    await discovery_request(client, queue, http_wire, slskd)

    (active,) = await in_section(client, "active", state="queued-remote")

    assert active["attempt"]["peer"] == FIRST_PEER
    assert slskd.searches == ["a-ha Take On Me", "a-ha Take On Me"]
    assert slskd.deleted_searches == 2


async def test_no_responses_while_slskd_is_logged_in_is_nothing_found(
    client, queue, http_wire, slskd, supervisor, soulseek_only
):
    slskd.responses = recorded("slskd/search_responses_adele_hello")  # []
    await discovery_request(client, queue, http_wire, slskd)

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == "Nothing found on Soulseek. YouTube is turned off."
    assert slskd.searches == ["a-ha Take On Me", "Take On Me"]  # then the title alone
    assert slskd.server_checks == 2  # once after each empty search


# --- Enqueueing ---------------------------------------------------------------------------------


async def test_an_enqueue_refused_while_slskd_is_logged_out_asks_again_once_it_is_back(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock
):
    def lapse(request: httpx.Request):
        # slskd loses its login just before the first enqueue.
        if request.url.path.endswith("/batches") and slskd.asks == 0:
            slskd.logged_in = False
        return None

    slskd.intercept = lapse
    checks_take_5_s(slskd, fake_clock, then=lambda: setattr(slskd, "logged_in", True), after=3)
    await discovery_request(client, queue, http_wire, slskd)

    (active,) = await in_section(client, "active", state="queued-remote")

    assert slskd.asks == 2
    assert len(active["attempts"]) == 1
    assert active["attempts"][0]["outcome"] is None
    transfer = slskd.only_transfer()
    slskd.finish(transfer)
    (done,) = await in_section(client, "finished")
    assert done["state"] == "sent"


async def test_an_enqueue_refused_again_right_after_slskd_came_back_is_the_peers(
    client, queue, http_wire, slskd, supervisor, fake_clock
):
    # The same file fails as slskd trouble twice in a row: it can't loop, the peer gets it.
    slskd.responses = many_peers(2)
    refused = [0]
    # The server-state checks say: logged out, back, logged out again right after; then fine.
    states = iter(["server_disconnected", "server_logged_in", "server_disconnected"])

    def refuse_first_peer(request: httpx.Request):
        if request.url.path == "/api/v0/server":
            state = next(states, "server_logged_in")
            return httpx.Response(200, json=recorded(f"slskd/{state}"))
        if request.url.path.endswith("/batches") and b'"peer1"' in request.content:
            refused[0] += 1
            return httpx.Response(500, json=recorded("slskd/enqueue_refused_logged_out"))
        return None

    slskd.intercept = refuse_first_peer
    checks_take_5_s(slskd, fake_clock)
    await discovery_request(client, queue, http_wire, slskd)

    request = await attempts_made(client, slskd, 2, transfers=1)

    assert refused[0] == 2
    assert request["attempts"][0]["outcome"] == "peer1 isn't online"


async def test_an_enqueue_refused_with_500_while_slskd_is_logged_in_is_the_peers(
    client, queue, http_wire, slskd, supervisor
):
    slskd.responses = many_peers(2)

    def broken_peer(request: httpx.Request):
        if request.url.path.endswith("/batches") and b'"peer1"' in request.content:
            return httpx.Response(500, json="Something went wrong with peer1")
        return None

    slskd.intercept = broken_peer
    await discovery_request(client, queue, http_wire, slskd)

    request = await attempts_made(client, slskd, 2, transfers=1)

    assert request["attempts"][0]["outcome"] == "peer1 couldn't be reached"
    assert slskd.server_checks == 1


async def test_an_enqueue_refused_with_another_4xx_while_slskd_is_logged_in_is_offline(
    client, queue, http_wire, slskd, supervisor
):
    slskd.responses = many_peers(2)

    def refused_peer(request: httpx.Request):
        if request.url.path.endswith("/batches") and b'"peer1"' in request.content:
            return httpx.Response(400, json="Bad request")
        return None

    slskd.intercept = refused_peer
    await discovery_request(client, queue, http_wire, slskd)

    request = await attempts_made(client, slskd, 2, transfers=1)

    assert request["attempts"][0]["outcome"] == "peer1 isn't online"


# --- Following a transfer -----------------------------------------------------------------------


async def test_a_transfer_slskd_cant_tell_about_for_20_s_carries_on_and_finishes(
    client, queue, http_wire, slskd, supervisor, fake_clock
):
    await set_settings(client, stuck_timeout_minutes=1)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    transfer = slskd.only_transfer()
    fake_clock.advance(seconds=50)  # queued at the peer for 50 s of the minute allowed

    # slskd doesn't answer about the transfer for 20 s (four checks), then does again.
    slskd.unreachable = lambda r: r.method == "GET" and r.url.path.endswith(f"/{transfer}")
    checks_take_5_s(slskd, fake_clock, then=lambda: setattr(slskd, "unreachable", lambda r: False),
                    after=4)  # fmt: skip
    await until(lambda: slskd.server_checks >= 4)  # the fourth ended the trouble
    asked = len(http_wire.requests)
    await until(lambda: len(http_wire.requests) > asked + 3)  # followed on meanwhile

    (active,) = await in_section(client, "active", state="queued-remote")
    assert active["attempts"][0]["outcome"] is None
    assert slskd.cancelled == []
    slskd.finish(transfer)
    (done,) = await in_section(client, "finished")
    assert done["state"] == "sent"
    assert len(done["attempts"]) == 1


async def test_a_transfer_slskd_cant_tell_about_for_longer_than_the_wait_gives_soulseek_up(
    client, queue, http_wire, slskd, supervisor, soulseek_only, fake_clock, folders
):
    slskd.responses = many_peers(2)
    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "active", state="queued-remote")
    transfer = slskd.only_transfer()
    (folders["downloads"] / slskd.destinations[transfer]).mkdir()  # slskd had started on it

    checks_take_5_s(slskd, fake_clock)
    slskd.unreachable = lambda r: r.method != "DELETE"  # cancelling still works

    (failed,) = await in_section(client, "finished")

    assert failed["error"] == OUT_OF_REACH
    assert failed["attempts"] == []  # no try used up: the wait isn't in "What was tried"
    assert slskd.cancelled == [transfer]
    assert not (folders["downloads"] / slskd.destinations[transfer]).exists()
    assert len(slskd.transfers) == 1  # the second peer wasn't asked
