"""An album's Release in the album table: the link from its tags, the tracklist fetched when the
album is first opened and cached after, Missing tracks in their place, `have/total` in the table
and the two chips (Has Missing tracks, No Release linked)."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app

MBID = "0e8e6a4b-1b70-4c3e-8a5f-2d6c7f0b1a11"
TITLES = [f"Song {n}" for n in range(1, 15)]


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(jobs_module, "async_session", maker)
    monkeypatch.setattr(scan_module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
async def client(session_maker, tmp_path, monkeypatch):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)

    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def track(tmp_path, audio_file):
    def _make(relpath: str, **tags) -> None:
        write_tags(audio_file("mp3", dest=tmp_path / "music" / relpath), TrackTags(**tags))

    return _make


def _release(titles: list[str]) -> dict:
    """A MusicBrainz release lookup reply: one disc of 1-second tracks."""
    return {
        "id": MBID,
        "title": "Fourteen",
        "date": "2001",
        "status": "Official",
        "release-group": {"primary-type": "Album"},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"rt-{n}",
                        "position": n,
                        "title": title,
                        "length": 1000,
                        "artist-credit": [{"name": "Band", "joinphrase": ""}],
                        "recording": {"id": f"rec-{n}"},
                    }
                    for n, title in enumerate(titles, start=1)
                ],
            }
        ],
    }


def _album_tracks(track, numbers) -> None:
    for n in numbers:
        track(f"band/{n:02}.mp3", title=f"Song {n}", track=n, album="Fourteen",
              album_artist="Band", musicbrainz_albumid=MBID)  # fmt: skip


async def _only_album(client) -> dict:
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    return album


async def test_a_tagged_album_is_linked_and_fetched_once_when_opened(client, track, http_wire):
    _album_tracks(track, range(1, 15))
    await scan_module.scan_library()
    album = await _only_album(client)
    assert album["release_source"] == "musicbrainz"
    assert (album["release_track_count"], album["missing_count"]) == (None, None)
    detail = (await client.get(f"/api/library/albums/{album['id']}")).json()
    assert detail["release"] == {"source": "musicbrainz", "release_id": MBID, "origin": "tags"}
    http_wire.respond(_release(TITLES))

    first = await client.get(f"/api/library/albums/{album['id']}/release")
    second = await client.get(f"/api/library/albums/{album['id']}/release")

    assert first.status_code == 200, first.text
    assert first.json() == second.json()
    assert len(http_wire.requests) == 1
    release = first.json()
    assert (release["title"], release["date"], release["type"]) == ("Fourteen", "2001", "Album")
    assert release["url"] == f"https://musicbrainz.org/release/{MBID}"

    refreshed = await client.post(f"/api/library/albums/{album['id']}/release/refresh")
    assert refreshed.status_code == 200
    assert len(http_wire.requests) == 2


async def test_missing_tracks_show_in_place_and_as_have_over_total(client, track, http_wire):
    _album_tracks(track, [n for n in range(1, 15) if n not in (3, 9)])
    track("other/01.mp3", title="Other", album="Elsewhere", album_artist="Somebody")
    await scan_module.scan_library()
    album = (await client.get("/api/library/albums", params={"q": "Fourteen"})).json()["albums"][0]
    http_wire.respond(_release(TITLES))

    release = (await client.get(f"/api/library/albums/{album['id']}/release")).json()

    missing = [t for t in release["tracks"] if t["track_id"] is None]
    assert [(t["disc"], t["position"], t["title"]) for t in missing] == [
        (1, 3, "Song 3"),
        (1, 9, "Song 9"),
    ]
    assert (release["matched"], release["total"]) == (12, 14)
    page = (await client.get("/api/library/albums")).json()
    fourteen = next(a for a in page["albums"] if a["album"] == "Fourteen")
    assert (fourteen["release_track_count"], fourteen["missing_count"]) == (14, 2)
    assert page["counts"] == {
        "scattered": 0,
        "missing": 1,
        "unlinked": 1,
        "pending_move": 0,
        "proposed": 0,
    }
    missing_chip = (await client.get("/api/library/albums", params={"filter": "missing"})).json()
    assert [a["album"] for a in missing_chip["albums"]] == ["Fourteen"]
    unlinked_chip = (await client.get("/api/library/albums", params={"filter": "unlinked"})).json()
    assert [a["album"] for a in unlinked_chip["albums"]] == ["Elsewhere"]
    assert unlinked_chip["albums"][0]["release_source"] is None


async def test_a_failed_fetch_says_so_and_the_album_still_opens(client, track, http_wire):
    _album_tracks(track, [1])
    await scan_module.scan_library()
    album = await _only_album(client)
    http_wire.respond(lambda request: httpx.Response(503))

    failed = await client.get(f"/api/library/albums/{album['id']}/release")

    assert failed.status_code == 502
    assert failed.json()["detail"] == "Couldn't load the Release."
    assert (await client.get(f"/api/library/albums/{album['id']}")).status_code == 200


async def test_an_unlinked_album_has_no_release(client, track):
    track("x/01.mp3", title="One", album="Plain", album_artist="X")
    await scan_module.scan_library()
    album = await _only_album(client)

    detail = (await client.get(f"/api/library/albums/{album['id']}")).json()
    response = await client.get(f"/api/library/albums/{album['id']}/release")

    assert detail["release"] is None
    assert response.status_code == 404
