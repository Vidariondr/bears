"""Helpers shared by the downloader's HTTP tests: waiting on the Downloader page's sections,
making Download requests from Discovery and the Library, and shaping the fake slskd's search
answers."""

import asyncio
import copy
import re

from bears.core.library import scan as scan_module
from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import lb_track, page, run_jobs, store_playlist

# The best file in the recorded search ("a-ha Take On Me"): electroneering2880's
# "1 - Take On Me.flac" (FLAC 16-bit, 228 s; a free upload slot, the fastest of the FLACs).
FIRST_PEER = "electroneering2880"
FIRST_FILE = "1 - Take On Me.flac"
# a-ha as the recorded peers spell it in their folders (some with U+2010).
A_HA = r"a[‐-]ha"


def renamed(responses: list[dict], old: str, new: str) -> list[dict]:
    """`responses` with the pattern `old` (any case) replaced by `new` in every file's path."""
    changed = copy.deepcopy(responses)
    for response in changed:
        for file in response["files"]:
            file["filename"] = re.sub(old, new, file["filename"], flags=re.I)
    return changed


async def until(condition, timeout: float = 15.0):
    """Wait (really) until `condition()` (sync or async) is truthy; returns its value. The limit
    is generous: the supervisor polls in tight fake-clock loops, slow on a busy machine."""
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        value = condition()
        if asyncio.iscoroutine(value):
            value = await value
        if value:
            return value
        assert asyncio.get_running_loop().time() < deadline, "timed out waiting"
        await asyncio.sleep(0.005)


async def sections(client) -> dict:
    response = await client.get("/api/downloader/requests")
    assert response.status_code == 200, response.text
    return response.json()


def titles(section: list[dict]) -> list[str]:
    return [r["title"] for r in section]


async def in_section(client, name: str, count: int = 1, state: str | None = None) -> list[dict]:
    """Wait until the Downloader page's section `name` holds `count` requests (all in `state`,
    when given)."""

    async def check():
        found = (await sections(client))[name]
        if len(found) != count or (state and any(r["state"] != state for r in found)):
            return None
        return found

    return await until(check)


async def discovery_request(client, queue, http_wire, slskd, title="Take On Me", **track) -> int:
    """Pick one Playlist track (a-ha, 228 s) to download; returns its Download request id."""
    track.setdefault("artist", "a-ha")
    track.setdefault("duration", 228_000)
    playlist_id = await store_playlist(
        client, queue, http_wire, [lb_track(title, track.pop("artist"), **track)]
    )
    http_wire.respond(slskd.handle)  # store_playlist answered ListenBrainz
    (row,) = (await page(client, playlist_id))["tracks"]
    response = await client.post(
        f"/api/discovery/playlists/{playlist_id}/downloads", json={"track_ids": [row["id"]]}
    )
    assert response.status_code == 200, response.text
    await run_jobs(queue)
    return playlist_id


async def discovery_status(client, playlist_id) -> dict | None:
    (row,) = (await page(client, playlist_id))["tracks"]
    return row["request"]


async def discovery_shows(client, playlist_id, status: str) -> dict:
    """Wait until Discovery shows the track's Download request as `status`: the downloader
    records it on the core request in a write after its own state, so the Downloader page can
    show it a moment earlier."""

    async def check():
        request = await discovery_status(client, playlist_id)
        return request if request and request["status"] == status else None

    return await until(check)


def without_lengths(responses: list[dict]) -> list[dict]:
    """The recorded responses with no file lengths, as from peers whose client doesn't report
    them (the Library's test tracks are a second long, the recorded files nearly 4 minutes)."""
    changed = copy.deepcopy(responses)
    for response in changed:
        for file in response["files"]:
            file.pop("length", None)
    return changed


async def library_request(client, track) -> int:
    """Redownload one Library track (a-ha, "Take On Me"); returns the Library track's id."""
    track("a-ha/01.mp3", title="Take On Me", artist="a-ha", album="Hunting High and Low")
    await scan_module.scan_library()
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    (row,) = (await client.get(f"/api/library/albums/{album['id']}")).json()["tracks"]
    response = await client.post(f"/api/library/tracks/{row['id']}/redownload")
    assert response.status_code == 200, response.text
    return row["id"]


async def library_status(client) -> dict | None:
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    (row,) = (await client.get(f"/api/library/albums/{album['id']}")).json()["tracks"]
    return row["download"]


async def library_shows(client, status: str) -> dict:
    """Wait until the Library row shows its Download request as `status` (it can lag the
    Downloader page by a write, as `discovery_shows` says)."""

    async def check():
        request = await library_status(client)
        return request if request and request["status"] == status else None

    return await until(check)


ARTISTS = ["a-ha", "A1", "Aqua", "Hurts"]


async def four_requests(client, queue, http_wire, slskd) -> int:
    """Pick four Playlist tracks, all "Take On Me" by different artists (the search answers the
    recorded responses for each, with the artist's name in the peers' folders in place of
    a-ha's); returns the Playlist's id."""
    for artist in ARTISTS:
        responses = copy.deepcopy(slskd.responses)
        for reply in responses:
            for shared in reply["files"]:
                shared["filename"] = re.sub(r"a[‐-]ha", artist, shared["filename"], flags=re.I)
        slskd.responses_for[f"{artist} Take On Me"] = responses
    playlist_id = await store_playlist(
        client,
        queue,
        http_wire,
        [lb_track("Take On Me", artist, mbid="", duration=228_000) for artist in ARTISTS],
    )
    http_wire.respond(slskd.handle)
    tracks = (await page(client, playlist_id))["tracks"]
    response = await client.post(
        f"/api/discovery/playlists/{playlist_id}/downloads",
        json={"track_ids": [t["id"] for t in tracks]},
    )
    assert response.status_code == 200, response.text
    await run_jobs(queue)
    return playlist_id


def many_peers(count: int, lengths: bool = True) -> list[dict]:
    """`count` peers each sharing the same qualifying "01 - Take On Me.mp3" (peer1, peer2...)."""
    first = recorded("slskd/search_responses")[0]
    responses = []
    for n in range(1, count + 1):
        response = copy.deepcopy(first)
        response["username"] = f"peer{n}"
        response["files"] = response["files"][:1]
        responses.append(response)
    return responses if lengths else without_lengths(responses)


def latest(slskd) -> str:
    return list(slskd.transfers)[-1]


async def attempts_made(
    client, slskd, count: int, transfers: int | None = None, section: str = "active"
) -> dict:
    """Wait until the request has made `count` attempts, is on the last one, and the fake slskd
    holds `transfers` transfers (`count` unless some peers weren't online); returns the
    request."""

    async def check():
        found = (await sections(client))[section]
        if len(slskd.transfers) != (count if transfers is None else transfers):
            return None
        if len(found) != 1 or len(found[0]["attempts"]) != count:
            return None
        request = found[0]
        if (
            request["attempt"] is None
            or request["attempt"]["peer"] != request["attempts"][-1]["peer"]
        ):
            return None
        return request

    return await until(check)


async def stuck(
    client, http_wire, slskd, fake_clock, count: int, transfers: int | None = None
) -> None:
    """Wait for the request's `count`-th attempt and for Bears to follow its transfer (the stuck
    timeout counts from there), then let it sit in the peer's queue for the stuck timeout (10
    minutes): a Soulseek try used up."""
    await attempts_made(client, slskd, count, transfers)
    followed = f"/{latest(slskd)}"
    await until(
        lambda: any(r.method == "GET" and r.url.path.endswith(followed) for r in http_wire.requests)
    )
    fake_clock.advance(minutes=10)


async def set_settings(client, **values) -> dict:
    response = await client.put("/api/downloader/settings", json=values)
    assert response.status_code == 200, response.text
    return response.json()


RELEASE_MBID = "5b0d4f4f-8a39-4c5e-9d0b-6f3cfb0a2c11"


def release() -> dict:
    """A MusicBrainz release lookup reply: "Four" by Band, four 1-second tracks."""
    tracks = [
        {
            "id": f"rt-{n}",
            "position": n,
            "title": f"Song {n}",
            "length": 1000,
            "artist-credit": [{"name": "Band", "joinphrase": ""}],
            "recording": {"id": f"rec-{n}"},
        }
        for n in range(1, 5)
    ]
    return {"id": RELEASE_MBID, "title": "Four", "media": [{"position": 1, "tracks": tracks}]}


def album_track(track, n: int):
    """Track `n` of "Four" by Band, as a Library file (`track` is the fixture)."""
    return track(f"band/{n:02}.mp3", title=f"Song {n}", artist="Band", track=n, album="Four",
                 album_artist="Band", musicbrainz_albumid=RELEASE_MBID)  # fmt: skip


async def missing_request(client, queue, http_wire, slskd, track, responses=None) -> int:
    """A linked album "Four" with tracks 1, 3 and 4 in the Library; downloads its Missing track
    "Song 2" (the search answers `responses`, the recorded files unless given, renamed to it)
    and returns the album's id."""
    for n in (1, 3, 4):
        album_track(track, n)
    await scan_module.scan_library()
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    http_wire.respond(release())
    assert (await client.get(f"/api/library/albums/{album['id']}/release")).status_code == 200
    http_wire.respond(slskd.handle)
    slskd.responses = without_lengths(
        renamed(renamed(responses or slskd.responses, "Take On Me", "Song 2"), A_HA, "Band")
    )
    await download_missing(client, queue, album["id"])
    return album["id"]


async def missing_shows(client, album_id: int, status: str) -> dict:
    """Wait until the album's Missing track "Song 2" shows its Download request as `status` on
    the Library's album page (it can lag the Downloader page by a write, as `discovery_shows`
    says): what the user sees before asking for it again."""

    async def check():
        response = await client.get(f"/api/library/albums/{album_id}/release")
        assert response.status_code == 200, response.text
        (song,) = [t for t in response.json()["tracks"] if t["release_track_id"] == "rt-2"]
        request = song["download"]
        return request if request and request["status"] == status else None

    return await until(check)


async def download_missing(client, queue, album_id: int) -> None:
    """Ask, from the Library's album page, for the album's Missing track "Song 2"."""
    response = await client.post(
        f"/api/library/albums/{album_id}/missing/download", json={"release_track_ids": ["rt-2"]}
    )
    assert response.status_code == 200, response.text
    await run_jobs(queue)
