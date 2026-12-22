"""Deleting a Playlist, or a row's opened ones: permanent, and a later check that still sees it
in ListenBrainz's list doesn't bring it back."""

import httpx
from sqlalchemy import func, select

from bears.modules.discovery.models import DiscoveryPlaylistTrack

USERNAME_KEY = "discovery.listenbrainz_username"


def mbid(n: int) -> str:
    return f"8f2c0d7e-0000-4000-8000-{n:012d}"


def entry(n: int, series: str, day: int) -> dict:
    return {
        "playlist": {
            "identifier": f"https://listenbrainz.org/playlist/{mbid(n)}",
            "date": f"2026-12-{day:02d}T22:13:00.000000+00:00",
            "title": f"{series} for rob",
            "track": [],
            "extension": {
                "https://musicbrainz.org/doc/jspf#playlist": {
                    "additional_metadata": {"algorithm_metadata": {"source_patch": series}}
                }
            },
        }
    }


# Three Weekly Exploration Playlists and one Daily Jams, each of two tracks.
LISTED = [
    entry(1, "weekly-exploration", 20),
    entry(2, "weekly-exploration", 13),
    entry(3, "weekly-exploration", 6),
    entry(4, "daily-jams", 21),
]
TRACKS = [
    {"title": "Emerald Rush", "creator": "Jon Hopkins", "duration": 336_000},
    {"title": "Spoken", "creator": "Hidden Orchestra", "duration": 344_640},
]


def listenbrainz(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/playlists/createdfor"):
        return httpx.Response(200, json={"count": len(LISTED), "offset": 0, "playlists": LISTED})
    return httpx.Response(200, json={"playlist": {"track": TRACKS}})


async def check(client, queue) -> None:
    assert (await client.post("/api/discovery/refresh")).status_code == 202
    while await queue._run_once():
        pass


async def store_all(client, queue, http_wire) -> dict[str, int]:
    """Let a check store every LISTED Playlist; returns their ids by MBID."""
    http_wire.respond(listenbrainz)
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})
    await check(client, queue)
    return {p["mbid"]: p["id"] for p in await cards(client)}


async def cards(client) -> list[dict]:
    body = (await client.get("/api/discovery/rows")).json()
    return [p for row in body["rows"] for p in row["playlists"]]


async def stored_mbids(client) -> set[str]:
    return {p["mbid"] for p in await cards(client)}


async def track_count(session_maker) -> int:
    async with session_maker() as session:
        return (await session.execute(select(func.count(DiscoveryPlaylistTrack.id)))).scalar_one()


async def test_a_deleted_playlist_and_its_tracks_are_gone(client, queue, http_wire, session_maker):
    ids = await store_all(client, queue, http_wire)

    response = await client.delete(f"/api/discovery/playlists/{ids[mbid(2)]}")

    assert response.status_code == 204
    assert await stored_mbids(client) == {mbid(1), mbid(3), mbid(4)}
    assert (await client.get(f"/api/discovery/playlists/{ids[mbid(2)]}")).status_code == 404
    assert await track_count(session_maker) == 3 * len(TRACKS)


async def test_a_check_that_still_lists_a_deleted_playlist_does_not_bring_it_back(
    client, queue, http_wire
):
    ids = await store_all(client, queue, http_wire)
    await client.delete(f"/api/discovery/playlists/{ids[mbid(2)]}")
    http_wire.requests.clear()

    await check(client, queue)

    assert await stored_mbids(client) == {mbid(1), mbid(3), mbid(4)}
    assert [r.url.path for r in http_wire.requests] == ["/1/user/rob/playlists/createdfor"]


async def test_deleting_a_playlist_that_is_not_stored_is_a_404(client, queue, http_wire):
    ids = await store_all(client, queue, http_wire)
    await client.delete(f"/api/discovery/playlists/{ids[mbid(2)]}")

    response = await client.delete(f"/api/discovery/playlists/{ids[mbid(2)]}")

    assert response.status_code == 404
    assert response.json()["detail"] == "This playlist isn't in Bears any more."


async def test_delete_opened_deletes_only_that_rows_opened_playlists(
    client, queue, http_wire, session_maker
):
    ids = await store_all(client, queue, http_wire)
    for n in (1, 3, 4):
        await client.post(f"/api/discovery/playlists/{ids[mbid(n)]}/opened")

    response = await client.delete("/api/discovery/rows/weekly-exploration/opened")

    assert response.status_code == 200
    body = response.json()
    row = next(r for r in body["rows"] if r["series"] == "weekly-exploration")
    assert [p["mbid"] for p in row["playlists"]] == [mbid(2)]
    assert await stored_mbids(client) == {mbid(2), mbid(4)}
    assert await track_count(session_maker) == 2 * len(TRACKS)

    http_wire.requests.clear()
    await check(client, queue)
    assert await stored_mbids(client) == {mbid(2), mbid(4)}
    assert [r.url.path for r in http_wire.requests] == ["/1/user/rob/playlists/createdfor"]


async def test_download_requests_made_from_a_deleted_playlist_go_on(
    client, queue, http_wire, downloader
):
    ids = await store_all(client, queue, http_wire)
    tracks = (await client.get(f"/api/discovery/playlists/{ids[mbid(2)]}")).json()["tracks"]
    await client.post(
        f"/api/discovery/playlists/{ids[mbid(2)]}/downloads",
        json={"track_ids": [tracks[0]["id"]]},
    )

    await client.delete(f"/api/discovery/playlists/{ids[mbid(2)]}")
    while await queue._run_once():
        pass

    assert [p["title"] for p in downloader.payloads] == ["Emerald Rush"]
    # The same track in another Playlist still shows the request.
    other = (await client.get(f"/api/discovery/playlists/{ids[mbid(1)]}")).json()["tracks"]
    assert [t["request"] and t["request"]["status"] for t in other] == ["requested", None]


async def test_delete_opened_on_an_unknown_row_is_refused(client):
    response = await client.delete("/api/discovery/rows/top-discoveries-of-2025/opened")

    assert response.status_code == 404
