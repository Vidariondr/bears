"""A ListenBrainz check that gets an answer which may pass on its own (the "Verifying your
browser" page, a 5xx, a timeout) tries that request once more; and ListenBrainz is sent Bears'
own User-Agent."""

import logging

import httpx

from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import (
    check,
    created_for,
    entry,
    lb_track,
    listen_as,
    listenbrainz,
    rows,
    with_tracks,
)

CREATED_FOR = recorded("listenbrainz/createdfor")
PLAYLIST = recorded("listenbrainz/playlist")
FIRST = "8f2c0d7e-0000-4000-8000-00000000000a"
SECOND = "8f2c0d7e-0000-4000-8000-00000000000b"
BOT_CHECK = httpx.Response(
    200,
    headers={"Content-Type": "text/html; charset=utf-8"},
    text="<html><title>Verifying your browser</title></html>",
)


def stored(body: dict) -> list[str]:
    return [p["mbid"] for r in body["rows"] for p in r["playlists"]]


def flaky(failing_path: str, failures: int, failure: httpx.Response, *, listed=CREATED_FOR):
    """ListenBrainz answering `failure` to the first `failures` requests for `failing_path`."""
    good = listenbrainz(listed, PLAYLIST)
    left = [failures]

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == failing_path and left[0] > 0:
            left[0] -= 1
            return failure
        return good(request)

    return reply


async def test_listenbrainz_is_sent_bears_user_agent(client, queue, http_wire):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)

    await check(client, queue)

    assert http_wire.requests
    for request in http_wire.requests:
        assert request.headers["User-Agent"].startswith("Bears/")


async def test_a_bot_check_page_once_then_json_stores_the_playlist(client, queue, http_wire):
    listed = created_for(entry(FIRST))
    http_wire.respond(flaky(f"/1/playlist/{FIRST}", 1, BOT_CHECK, listed=listed))
    await listen_as(client)

    await check(client, queue)

    body = await rows(client)
    assert stored(body) == [FIRST]
    assert body["notice"] is None
    assert [r.url.path for r in http_wire.requests].count(f"/1/playlist/{FIRST}") == 2


async def test_a_bot_check_page_twice_fails_the_check_and_keeps_what_was_stored(
    client, queue, http_wire, caplog
):
    listed = created_for(
        entry(FIRST, date="2026-12-20T22:13:00+00:00"),
        entry(SECOND, date="2026-12-13T22:13:00+00:00"),
    )
    http_wire.respond(flaky(f"/1/playlist/{SECOND}", 2, BOT_CHECK, listed=listed))
    await listen_as(client)

    with caplog.at_level(logging.INFO):
        await check(client, queue)

    body = await rows(client)
    assert stored(body) == [FIRST]
    assert body["notice"] == "Couldn't reach ListenBrainz, so these playlists may be out of date."
    assert [r.url.path for r in http_wire.requests].count(f"/1/playlist/{SECOND}") == 2
    # One warning saying what failed, and no traceback anywhere.
    assert [r for r in caplog.records if r.exc_info] == []
    [warning] = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert "HTML instead of JSON" in warning.getMessage()
    assert f"/1/playlist/{SECOND}" in warning.getMessage()


async def test_a_500_then_json_from_createdfor_passes(client, queue, http_wire):
    http_wire.respond(flaky("/1/user/rob/playlists/createdfor", 1, httpx.Response(500)))
    await listen_as(client)

    await check(client, queue)

    body = await rows(client)
    assert body["notice"] is None
    assert len(stored(body)) == 3


async def test_a_timeout_then_json_passes(client, queue, http_wire):
    good = listenbrainz(created_for(entry(FIRST)), with_tracks([lb_track("Song", "Artist")]))
    left = [1]

    def reply(request: httpx.Request) -> httpx.Response:
        if left[0]:
            left[0] -= 1
            raise httpx.ReadTimeout("timed out", request=request)
        return good(request)

    http_wire.respond(reply)
    await listen_as(client)

    await check(client, queue)

    body = await rows(client)
    assert body["notice"] is None
    assert stored(body) == [FIRST]


async def test_a_404_is_not_tried_again(client, queue, http_wire, caplog):
    http_wire.respond(lambda request: httpx.Response(404))
    await listen_as(client, "robb")

    await check(client, queue)

    assert (await rows(client))["notice"].startswith('ListenBrainz has no user "robb"')
    assert len(http_wire.requests) == 1
    assert [r for r in caplog.records if r.exc_info] == []
