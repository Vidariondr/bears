"""ListenBrainz Playlists on Discovery's home: the check that stores each new Weekly Exploration,
Weekly Jams and Daily Jams Playlist with its tracks, and the rows the home shows."""

import copy

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.jobs import JobQueue
from bears.core.models import Base
from bears.main import app
from bears.modules.discovery import playlists as playlists_module
from bears.tests.http_wire import recorded

USERNAME_KEY = "discovery.listenbrainz_username"
CREATED_FOR = recorded("listenbrainz/createdfor")
PLAYLIST = recorded("listenbrainz/playlist")
DAILY_JAMS = "ff1a1044-f7ba-473d-ada2-e4dff230ca66"
WEEKLY_EXPLORATION = "55f2a01f-3974-46ca-8461-a8a84886eba4"
WEEKLY_JAMS = "54cc305b-f68e-4ab8-a2b9-3188727a3b5b"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, playlists_module):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
def queue():
    fresh = JobQueue()
    playlists_module.register_refresh_job(fresh)
    # Not monkeypatch: Starlette's State keeps its attributes in a dict monkeypatch can't restore.
    before = app.state.job_queue
    app.state.job_queue = fresh
    yield fresh
    app.state.job_queue = before


@pytest.fixture
async def client(session_maker, queue):
    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


def listenbrainz(created_for=CREATED_FOR):
    """A ListenBrainz answering the playlist list and any playlist's tracks."""

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/playlists/createdfor"):
            return httpx.Response(200, json=created_for)
        return httpx.Response(200, json=PLAYLIST)

    return reply


async def check(client, queue) -> None:
    response = await client.post("/api/discovery/refresh")
    assert response.status_code == 202
    while await queue._run_once():
        pass


async def rows(client) -> dict:
    response = await client.get("/api/discovery/rows")
    assert response.status_code == 200
    return response.json()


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
    http_wire.respond(listenbrainz())
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})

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
    http_wire.respond(listenbrainz())
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})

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
    http_wire.respond(listenbrainz(older))
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})

    await check(client, queue)

    assert mbids(await rows(client))["weekly-jams"] == [WEEKLY_JAMS, "older-weekly-jams"]


async def test_a_second_check_fetches_and_stores_nothing_already_stored(client, queue, http_wire):
    http_wire.respond(listenbrainz())
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})
    await check(client, queue)
    first = await rows(client)
    http_wire.requests.clear()

    await check(client, queue)

    assert await rows(client) == first
    assert [r.url.path for r in http_wire.requests] == ["/1/user/rob/playlists/createdfor"]


async def test_a_listenbrainz_error_keeps_what_is_stored_and_shows_a_notice(
    client, queue, http_wire
):
    http_wire.respond(listenbrainz())
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})
    await check(client, queue)
    stored = mbids(await rows(client))
    assert (await rows(client))["notice"] is None

    http_wire.respond(lambda request: httpx.Response(503))
    await check(client, queue)

    body = await rows(client)
    assert mbids(body) == stored
    assert body["notice"].startswith("Couldn't reach ListenBrainz")

    # The next good check clears it.
    http_wire.respond(listenbrainz())
    await check(client, queue)
    assert (await rows(client))["notice"] is None


async def test_rows_say_while_a_check_is_running(client, queue, http_wire):
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})

    await client.post("/api/discovery/refresh")
    await client.post("/api/discovery/refresh")  # a no-op while one is queued

    assert (await rows(client))["checking"] is True
    http_wire.respond(listenbrainz())
    assert await queue._run_once()
    assert not await queue._run_once()
    assert (await rows(client))["checking"] is False


async def edit_rows(client, order: list[str], hidden: list[str]) -> httpx.Response:
    return await client.put("/api/discovery/rows", json={"order": order, "hidden": hidden})


async def test_edited_rows_come_back_in_their_order_without_the_hidden_ones(
    client, queue, http_wire
):
    http_wire.respond(listenbrainz())
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})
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
    http_wire.respond(listenbrainz())
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})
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
    http_wire.respond(listenbrainz())
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})
    await check(client, queue)
    await edit_rows(client, ROW_ORDER, ["daily-jams"])
    assert (await rows(client))["checking"] is False

    body = (await edit_rows(client, ROW_ORDER, [])).json()

    assert body["checking"] is True
    assert mbids(body)["daily-jams"] == [DAILY_JAMS]


async def test_hiding_a_series_or_reordering_starts_no_check(client, queue, http_wire):
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})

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
