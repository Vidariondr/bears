"""ListenBrainz Playlists on Discovery's home: the check that stores each new Weekly Exploration,
Weekly Jams and Daily Jams Playlist with its tracks, and the rows the home shows."""

import copy

import httpx
import pytest
from sqlalchemy import select

from bears.modules.discovery.models import DeletedDiscoveryPlaylist, DiscoveryPlaylist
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
DAILY_JAMS = "ff1a1044-f7ba-473d-ada2-e4dff230ca66"
WEEKLY_EXPLORATION = "55f2a01f-3974-46ca-8461-a8a84886eba4"
WEEKLY_JAMS = "54cc305b-f68e-4ab8-a2b9-3188727a3b5b"


def mbids(body: dict) -> dict[str, list[str]]:
    return {row["series"]: [p["mbid"] for p in row["playlists"]] for row in body["rows"]}


async def test_without_a_username_the_home_has_empty_rows_and_nothing_is_checked(
    client, queue, http_wire
):
    await check(client, queue)

    body = await rows(client)
    assert body["username"] == ""
    assert mbids(body) == {"weekly-exploration": [], "weekly-jams": [], "daily-jams": []}
    assert http_wire.requests == []


async def test_a_check_stores_the_three_series_and_skips_the_others(client, queue, http_wire):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)

    await check(client, queue)

    body = await rows(client)
    assert body["username"] == "rob"
    assert mbids(body) == {
        "weekly-exploration": [WEEKLY_EXPLORATION],
        "weekly-jams": [WEEKLY_JAMS],
        "daily-jams": [DAILY_JAMS],
    }
    assert [r.url.path for r in http_wire.requests] == [
        "/1/user/rob/playlists/createdfor",
        f"/1/playlist/{DAILY_JAMS}",
        f"/1/playlist/{WEEKLY_EXPLORATION}",
        f"/1/playlist/{WEEKLY_JAMS}",
    ]
    assert http_wire.requests[0].url.params["count"] == "100"


async def test_rows_carry_each_playlists_card(client, queue, http_wire):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)

    await check(client, queue)

    row = next(r for r in (await rows(client))["rows"] if r["series"] == "daily-jams")
    assert row["name"] == "Daily Jams"
    assert row["blurb"]
    [card] = row["playlists"]
    assert card["date"] == "2026-12-15T23:03:25.723316+00:00"
    assert card["track_count"] == 5
    assert card["new"] is True
    # The first four distinct covers, as Cover Art Archive 250px thumbnails.
    assert len(card["covers"]) == 4
    assert card["covers"][0] == (
        "https://coverartarchive.org/release/2763165d-02a2-414f-a26c-0362cc537baf/22277661395-250.jpg"
    )
    assert len(set(card["covers"])) == 4


async def test_rows_list_a_series_newest_first(client, queue, http_wire):
    older = copy.deepcopy(CREATED_FOR)
    # A second Weekly Jams a week older than the recorded one.
    entry = copy.deepcopy(
        next(e for e in older["playlists"] if e["playlist"]["identifier"].endswith(WEEKLY_JAMS))
    )
    entry["playlist"]["identifier"] = "https://listenbrainz.org/playlist/older-weekly-jams"
    entry["playlist"]["date"] = "2026-08-16T22:07:13.829812+00:00"
    older["playlists"].insert(0, entry)
    http_wire.respond(listenbrainz(older, PLAYLIST))
    await listen_as(client)

    await check(client, queue)

    assert mbids(await rows(client))["weekly-jams"] == [WEEKLY_JAMS, "older-weekly-jams"]


async def test_a_second_check_fetches_and_stores_nothing_already_stored(client, queue, http_wire):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)
    await check(client, queue)
    first = await rows(client)
    http_wire.requests.clear()

    await check(client, queue)

    assert await rows(client) == first
    assert [r.url.path for r in http_wire.requests] == ["/1/user/rob/playlists/createdfor"]


async def test_a_listenbrainz_error_keeps_what_is_stored_and_shows_a_notice(
    client, queue, http_wire
):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)
    await check(client, queue)
    stored = mbids(await rows(client))
    assert (await rows(client))["notice"] is None

    http_wire.respond(lambda request: httpx.Response(503))
    await check(client, queue)

    body = await rows(client)
    assert mbids(body) == stored
    assert body["notice"].startswith("Couldn't reach ListenBrainz")

    # The next good check clears it.
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await check(client, queue)
    assert (await rows(client))["notice"] is None


async def test_rows_say_while_a_check_is_running(client, queue, http_wire):
    await listen_as(client)

    await client.post("/api/discovery/refresh")
    await client.post("/api/discovery/refresh")  # a no-op while one is queued

    assert (await rows(client))["checking"] is True
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    assert await queue._run_once()
    assert not await queue._run_once()
    assert (await rows(client))["checking"] is False


async def edit_rows(client, order: list[str], hidden: list[str]) -> httpx.Response:
    return await client.put("/api/discovery/rows", json={"order": order, "hidden": hidden})


async def test_edited_rows_come_back_in_their_order_without_the_hidden_ones(
    client, queue, http_wire
):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)
    await check(client, queue)

    response = await edit_rows(
        client, ["daily-jams", "weekly-exploration", "weekly-jams"], ["weekly-jams"]
    )

    assert response.status_code == 200
    body = await rows(client)
    assert [r["series"] for r in body["rows"]] == ["daily-jams", "weekly-exploration"]
    # The Edit rows panel lists every series, hidden ones too, in row order.
    assert body["layout"] == [
        {"series": "daily-jams", "name": "Daily Jams", "hidden": False},
        {"series": "weekly-exploration", "name": "Weekly Exploration", "hidden": False},
        {"series": "weekly-jams", "name": "Weekly Jams", "hidden": True},
    ]


ROW_ORDER = ["weekly-exploration", "weekly-jams", "daily-jams"]


async def test_a_check_fetches_and_stores_nothing_of_a_hidden_series(client, queue, http_wire):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)
    await edit_rows(client, ROW_ORDER, ["daily-jams"])

    await check(client, queue)

    assert f"/1/playlist/{DAILY_JAMS}" not in [r.url.path for r in http_wire.requests]
    # Not stored either: shown again without a check, its row is empty.
    http_wire.respond(lambda request: httpx.Response(503))
    await edit_rows(client, ROW_ORDER, [])
    assert mbids(await rows(client))["daily-jams"] == []


async def test_showing_a_hidden_series_checks_and_brings_back_its_stored_playlists(
    client, queue, http_wire
):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client)
    await check(client, queue)
    await edit_rows(client, ROW_ORDER, ["daily-jams"])
    assert (await rows(client))["checking"] is False

    body = (await edit_rows(client, ROW_ORDER, [])).json()

    assert body["checking"] is True
    assert mbids(body)["daily-jams"] == [DAILY_JAMS]


async def test_hiding_a_series_or_reordering_starts_no_check(client, queue, http_wire):
    await listen_as(client)

    await edit_rows(client, list(reversed(ROW_ORDER)), ["weekly-jams"])

    assert (await rows(client))["checking"] is False


@pytest.mark.parametrize(
    ("order", "hidden"),
    [
        (["weekly-exploration", "weekly-jams"], []),
        (["weekly-exploration", "weekly-jams", "daily-jams", "daily-jams"], []),
        (["weekly-exploration", "weekly-jams", "lb-radio"], []),
        (ROW_ORDER, ["lb-radio"]),
    ],
)
async def test_an_edit_that_does_not_list_each_series_once_is_refused(client, order, hidden):
    response = await edit_rows(client, order, hidden)

    assert response.status_code == 400
    assert [r["series"] for r in (await rows(client))["rows"]] == ROW_ORDER


def changed_mid_check(change):
    """A ListenBrainz that, while a check lists the Playlists, lets the user `change` something
    (awaited once): the running check has already read the old settings."""
    reply = listenbrainz(CREATED_FOR, PLAYLIST)
    changed = False

    async def answer(request: httpx.Request) -> httpx.Response:
        nonlocal changed
        if not changed:
            changed = True
            await change()
        return reply(request)

    return answer


async def test_showing_a_hidden_series_while_a_check_runs_checks_again(client, queue, http_wire):
    await listen_as(client)
    await edit_rows(client, ROW_ORDER, ["daily-jams"])
    http_wire.respond(changed_mid_check(lambda: edit_rows(client, ROW_ORDER, [])))

    await check(client, queue)

    assert mbids(await rows(client))["daily-jams"] == [DAILY_JAMS]


async def test_a_new_username_while_a_check_runs_checks_again(client, queue, http_wire):
    await listen_as(client, "someone-else")

    async def new_username():
        await listen_as(client, "rob")
        assert (await client.post("/api/discovery/refresh")).json()["started"] is True

    http_wire.respond(changed_mid_check(new_username))

    await check(client, queue)

    assert "/1/user/rob/playlists/createdfor" in [r.url.path for r in http_wire.requests]


async def test_a_refresh_while_one_is_queued_adds_no_second_check(client, queue):
    await listen_as(client)

    first = (await client.post("/api/discovery/refresh")).json()
    second = (await client.post("/api/discovery/refresh")).json()

    assert first["started"] is True
    assert second == {"job_id": first["job_id"], "started": False}


ANNAS = "8f2c0d7e-0000-4000-8000-0000000000a1"


def annas_listenbrainz():
    """ListenBrainz with one Weekly Exploration for "anna"; any other user has the recorded ones."""
    rob = listenbrainz(CREATED_FOR, PLAYLIST)
    anna = listenbrainz(created_for(entry(ANNAS)), with_tracks([lb_track("Song", "Artist")]))

    def reply(request: httpx.Request) -> httpx.Response:
        return (anna if "/user/anna/" in request.url.path else rob)(request)

    return reply


async def stored_mbids(session_maker) -> set[str]:

    async with session_maker() as session:
        kept = set((await session.execute(select(DiscoveryPlaylist.mbid))).scalars())
        kept |= set((await session.execute(select(DeletedDiscoveryPlaylist.mbid))).scalars())
        return kept


async def test_a_new_username_drops_the_old_users_playlists(
    client, queue, http_wire, session_maker
):
    http_wire.respond(annas_listenbrainz())
    await listen_as(client, "rob")
    await check(client, queue)
    deleted = next(p["id"] for r in (await rows(client))["rows"] for p in r["playlists"])
    assert (await client.delete(f"/api/discovery/playlists/{deleted}")).status_code == 204

    await listen_as(client, "anna")
    # Before the check: the home already shows none of rob's.
    assert mbids(await rows(client)) == {
        "weekly-exploration": [],
        "weekly-jams": [],
        "daily-jams": [],
    }
    await check(client, queue)

    assert mbids(await rows(client))["weekly-exploration"] == [ANNAS]
    # rob's are gone for good, the deleted one too.
    assert await stored_mbids(session_maker) == {ANNAS}


async def test_the_same_username_in_other_case_keeps_the_playlists(client, queue, http_wire):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client, "rob")
    await check(client, queue)
    stored = mbids(await rows(client))

    await listen_as(client, "ROB")
    assert mbids(await rows(client)) == stored
    await check(client, queue)

    assert mbids(await rows(client)) == stored


async def test_a_username_listenbrainz_does_not_know_keeps_the_playlists(
    client, queue, http_wire, session_maker
):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client, "rob")
    await check(client, queue)
    stored = await stored_mbids(session_maker)

    http_wire.respond(lambda request: httpx.Response(404))
    await listen_as(client, "robb")
    await check(client, queue)
    assert (await rows(client))["notice"].startswith('ListenBrainz has no user "robb"')

    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client, "rob")
    assert await stored_mbids(session_maker) == stored
    assert mbids(await rows(client))["weekly-exploration"] == [WEEKLY_EXPLORATION]


async def test_clearing_the_username_and_setting_it_back_keeps_the_playlists(
    client, queue, http_wire
):
    http_wire.respond(listenbrainz(CREATED_FOR, PLAYLIST))
    await listen_as(client, "rob")
    await check(client, queue)
    stored = mbids(await rows(client))

    await listen_as(client, "")
    await check(client, queue)
    await listen_as(client, "rob")

    assert mbids(await rows(client)) == stored
