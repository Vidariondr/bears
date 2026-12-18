"""Rate limiting and retry for the outside metadata services (importer backlog issue 16), seen
through the real client functions and the `http_wire` stand-in for the network.

Tests set short intervals with `http.set_pacing`, so the published rates (seconds apart for
iTunes) don't slow the suite; what's checked is the behavior, not the numbers."""

import asyncio
import itertools
import time

import httpx
import pytest

from bears.core import http
from bears.core.metadata_apis import deezer, musicbrainz

INTERVAL = 0.2


def pace(**overrides: float) -> None:
    http.set_pacing(
        http.Pacing(
            min_interval_s={"musicbrainz": INTERVAL, "deezer": INTERVAL, **overrides},
            retry_backoff_s=0.05,
            retry_wait_cap_s=0.5,
            user_wait_budget_s=1.0,
        )
    )


def stamp_requests(http_wire, reply=lambda _r: httpx.Response(200, json={})):
    """Answer every request with `reply`; returns the (url path, monotonic time) of each."""
    seen: list[tuple[str, float]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, time.monotonic()))
        return reply(request)

    http_wire.respond(handler)
    return seen


async def test_back_to_back_calls_to_one_service_are_spaced_by_its_interval(http_wire):
    pace()
    seen = stamp_requests(http_wire)

    await asyncio.gather(*(musicbrainz.search_releases(f"q{i}") for i in range(3)))

    times = [t for _path, t in seen]
    assert len(times) == 3
    gaps = [b - a for a, b in itertools.pairwise(times)]
    assert all(gap >= INTERVAL * 0.9 for gap in gaps), gaps


async def test_a_call_to_one_service_does_not_wait_for_another_services_limit(http_wire):
    pace(musicbrainz=2.0)
    seen = stamp_requests(http_wire)
    await musicbrainz.search_releases("first")

    started = time.monotonic()
    await deezer.search_album("q")

    assert time.monotonic() - started < INTERVAL
    assert [path for path, _t in seen] == ["/ws/2/release", "/search/album"]


def answers(*replies):
    """Reply to successive requests with `replies` in order (an exception is raised)."""
    queue = list(replies)

    def reply(request: httpx.Request) -> httpx.Response:
        next_reply = queue.pop(0)
        if isinstance(next_reply, Exception):
            raise next_reply
        return next_reply

    return reply


async def test_a_busy_answer_then_a_good_one_succeeds_after_one_retry(http_wire):
    pace()
    seen = stamp_requests(
        http_wire,
        answers(httpx.Response(503), httpx.Response(200, json={"releases": [{"id": "r1"}]})),
    )

    result = await musicbrainz.search_releases("q")

    assert result == {"releases": [{"id": "r1"}]}
    assert len(seen) == 2


async def test_two_busy_answers_fail_the_call(http_wire):
    pace()
    seen = stamp_requests(http_wire, answers(httpx.Response(503), httpx.Response(503)))

    with pytest.raises(httpx.HTTPStatusError):
        await musicbrainz.search_releases("q")
    assert len(seen) == 2


async def test_not_found_is_not_retried(http_wire):
    pace()
    seen = stamp_requests(http_wire, answers(httpx.Response(404)))

    with pytest.raises(httpx.HTTPStatusError):
        await musicbrainz.lookup_recording("missing")
    assert len(seen) == 1


async def test_a_timeout_is_retried_once(http_wire):
    pace()
    seen = stamp_requests(
        http_wire, answers(httpx.ReadTimeout("slow"), httpx.Response(200, json={"data": []}))
    )

    assert await deezer.search_track("q") == {"data": []}
    assert len(seen) == 2


def retry_gap(seen) -> float:
    (_p1, first), (_p2, second) = seen
    return second - first


async def test_retry_after_is_honoured(http_wire):
    pace()  # backoff 0.05 s, cap 0.5 s
    seen = stamp_requests(
        http_wire,
        answers(
            httpx.Response(429, headers={"Retry-After": "0.3"}),
            httpx.Response(200, json={"data": []}),
        ),
    )

    await deezer.search_track("q")

    assert retry_gap(seen) >= 0.3


async def test_a_long_retry_after_is_capped(http_wire):
    pace()  # cap 0.5 s
    seen = stamp_requests(
        http_wire,
        answers(
            httpx.Response(503, headers={"Retry-After": "120"}),
            httpx.Response(200, json={"data": []}),
        ),
    )

    await deezer.search_track("q")

    assert 0.5 <= retry_gap(seen) < 1.0


def record_queries(http_wire) -> list[str]:
    queries: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        queries.append(request.url.params["query"])
        return httpx.Response(200, json={})

    http_wire.respond(handler)
    return queries


async def test_a_call_the_user_is_waiting_on_goes_ahead_of_queued_background_calls(http_wire):
    pace()
    queries = record_queries(http_wire)
    background = [
        asyncio.create_task(musicbrainz.search_releases(f"background {i}")) for i in range(3)
    ]
    await asyncio.sleep(INTERVAL / 4)  # the first is sent, the other two wait their turn

    with http.user_waiting():
        await musicbrainz.search_releases("user")
    await asyncio.gather(*background)

    assert queries == ["background 0", "user", "background 1", "background 2"]


async def test_a_call_the_user_is_waiting_on_gives_up_rather_than_wait_past_its_budget(http_wire):
    pace(musicbrainz=3.0)  # budget 1 s
    queries = record_queries(http_wire)
    await musicbrainz.search_releases("background")

    started = time.monotonic()
    with http.user_waiting(), pytest.raises(httpx.TransportError):
        await musicbrainz.search_releases("user")

    assert time.monotonic() - started < 1.5
    assert queries == ["background"]


async def test_retry_after_zero_retries_without_the_backoff(http_wire):
    http.set_pacing(
        http.Pacing(min_interval_s={"deezer": 0.0}, retry_backoff_s=0.5, retry_wait_cap_s=1.0)
    )
    seen = stamp_requests(
        http_wire,
        answers(
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, json={"data": []}),
        ),
    )

    await deezer.search_track("q")

    assert retry_gap(seen) < 0.25
