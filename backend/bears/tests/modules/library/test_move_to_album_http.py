"""Moving one Library track to another album over HTTP (the track modal's "Move to album"): the
album-level tags come from the target album, the track and disc number from its cached Release
tracklist when the track is one of its Missing tracks, and the move goes through the edit
engine's preview (PID prompt, where the file goes, Pending move)."""

import asyncio

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import scan as scan_module
from bears.core.library import scan_library
from bears.core.library_edits import engine as engine_module
from bears.core.library_edits import moves
from bears.core.models import Base
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.main import app
from bears.tests.core.test_library_edits import FakeNavidrome

MBID = "0e8e6a4b-1b70-4c3e-8a5f-2d6c7f0b1a11"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, scan_module, engine_module, moves):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await moves.stop()
    await engine.dispose()


@pytest.fixture
def music(tmp_path, monkeypatch, session_maker):
    root = (tmp_path / "music").resolve()
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(scan_module.settings, "db_path", tmp_path / "state" / "bears.db")
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "")
    monkeypatch.setattr(moves, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(moves, "RETRY_SECONDS", 0.01)
    return root


@pytest.fixture
async def client(session_maker, music):
    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def track(music, audio_file):
    def _make(relpath: str, **tags):
        path = audio_file("mp3", dest=music / relpath)
        write_tags(path, TrackTags(**tags))
        return path

    return _make


def _release() -> dict:
    """A MusicBrainz release lookup reply: Fourteen's four 1-second tracks."""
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
                        "title": f"Song {n}",
                        "length": 1000,
                        "artist-credit": [{"name": "Band", "joinphrase": ""}],
                        "recording": {"id": f"rec-{n}"},
                    }
                    for n in range(1, 5)
                ],
            }
        ],
    }


def _services(navidrome: FakeNavidrome):
    """MusicBrainz answers with Fourteen; everything else is Navidrome."""

    def handle(request: httpx.Request) -> httpx.Response:
        if "musicbrainz" in request.url.host:
            return httpx.Response(200, json=_release())
        return navidrome(request)

    return handle


async def _album_id(client, name: str) -> int:
    page = (await client.get("/api/library/albums", params={"q": name})).json()
    return next(a["id"] for a in page["albums"] if a["album"] == name)


async def _track_id(client, album_id: int) -> int:
    (only,) = (await client.get(f"/api/library/albums/{album_id}")).json()["tracks"]
    return only["id"]


async def test_a_single_moves_into_its_linked_album_as_a_missing_track(
    client, track, music, http_wire, monkeypatch
):
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "admin")
    monkeypatch.setattr(scan_module.settings, "navidrome_url", "http://navidrome:4533")
    monkeypatch.setattr(scan_module.settings, "navidrome_password", "secret")
    navidrome = FakeNavidrome()
    http_wire.respond(_services(navidrome))
    for n in (1, 2, 4):
        track(f"Band/Fourteen/{n:02} - Song {n}.mp3", title=f"Song {n}", artist="Band", track=n,
              album="Fourteen", album_artist="Band", year=2001, musicbrainz_albumid=MBID,
              musicbrainz_trackid=f"rec-{n}", musicbrainz_releasetrackid=f"rt-{n}")  # fmt: skip
    single = track(
        "Band/Song 3/01 - Song 3.mp3", title="Song 3", artist="Band", track=1,
        album="Song 3", album_artist="Band", year=2000, musicbrainz_trackid="rec-3",
        musicbrainz_albumid="single-id", musicbrainz_releasetrackid="single-rt",
    )  # fmt: skip
    await scan_library()
    fourteen = await _album_id(client, "Fourteen")
    await client.get(f"/api/library/albums/{fourteen}/release")  # caches the tracklist
    track_id = await _track_id(client, await _album_id(client, "Song 3"))
    navidrome.scanning = True
    move = {"album_id": fourteen}

    shown = await client.post(
        f"/api/library/tracks/{track_id}/move-to-album", json={**move, "dry_run": True}
    )
    saved = await client.post(
        f"/api/library/tracks/{track_id}/move-to-album",
        json={**move, "confirm": shown.json()["confirm"]},
    )
    await asyncio.sleep(0.05)

    assert shown.status_code == 200, shown.text
    preview = shown.json()
    assert preview["verdict"] == "changes"
    assert preview["moves_to"] == "Band/Fourteen/03 - Song 3.mp3"
    assert preview["move_waits"] is True
    assert preview["warnings"] == []
    assert saved.status_code == 200, saved.text
    assert saved.json()["pending_move"] == "Band/Fourteen/03 - Song 3.mp3"
    tags = read_tags(single)
    assert (tags.album, tags.album_artist, tags.year) == ("Fourteen", "Band", 2001)
    assert (tags.track, tags.disc) == (3, 1)
    assert tags.musicbrainz_albumid == MBID
    assert tags.musicbrainz_releasetrackid == "rt-3"
    assert (tags.title, tags.musicbrainz_trackid) == ("Song 3", "rec-3")
    page = (await client.get("/api/library/albums")).json()
    assert [(a["album"], a["missing_count"]) for a in page["albums"]] == [("Fourteen", 0)]
    edits = (await client.get("/api/library/edits")).json()
    assert edits[0]["label"] == "Move “Song 3” to “Fourteen”"

    navidrome.scanning = False
    await moves.settled()
    assert read_tags(music / "Band/Fourteen/03 - Song 3.mp3").album == "Fourteen"


async def test_into_an_unlinked_album_the_number_stays_and_a_taken_one_warns(client, track, music):
    track("Pixies/Doolittle/01 - Debaser.mp3", title="Debaser", artist="Pixies", track=1,
          album="Doolittle", album_artist="Pixies", year=1989)  # fmt: skip
    single = track(
        "Pixies/Tame/01 - Tame.mp3", title="Tame", artist="Pixies", track=1,
        album="Tame", album_artist="Pixies", musicbrainz_releasetrackid="rt-x",
    )  # fmt: skip
    await scan_library()
    doolittle = await _album_id(client, "Doolittle")
    track_id = await _track_id(client, await _album_id(client, "Tame"))
    move = {"album_id": doolittle}

    shown = await client.post(
        f"/api/library/tracks/{track_id}/move-to-album", json={**move, "dry_run": True}
    )
    saved = await client.post(
        f"/api/library/tracks/{track_id}/move-to-album",
        json={**move, "confirm": shown.json()["confirm"]},
    )

    preview = shown.json()
    assert preview["warnings"] == ["Track 1 is already taken in “Doolittle”."]
    assert preview["moves_to"] == "Pixies/Doolittle/01 - Tame.mp3"
    assert saved.status_code == 200, saved.text
    tags = read_tags(music / "Pixies/Doolittle/01 - Tame.mp3")
    assert (tags.album, tags.year, tags.track) == ("Doolittle", 1989, 1)
    assert tags.musicbrainz_releasetrackid is None
    assert not single.exists()


async def test_moving_into_an_unknown_album_is_404(client, track):
    track("Pixies/Tame/01 - Tame.mp3", title="Tame", album="Tame", album_artist="Pixies")
    await scan_library()
    track_id = await _track_id(client, await _album_id(client, "Tame"))

    response = await client.post(
        f"/api/library/tracks/{track_id}/move-to-album", json={"album_id": 999}
    )

    assert response.status_code == 404


async def _move(client, track_id: int, album_id: int) -> dict:
    """Preview then save a move; returns the preview."""
    move = {"album_id": album_id}
    shown = await client.post(
        f"/api/library/tracks/{track_id}/move-to-album", json={**move, "dry_run": True}
    )
    assert shown.status_code == 200, shown.text
    saved = await client.post(
        f"/api/library/tracks/{track_id}/move-to-album",
        json={**move, "confirm": shown.json()["confirm"]},
    )
    assert saved.status_code == 200, saved.text
    return shown.json()


def _slip(track, *discs):
    """The Slip, one track per given disc value (None = no disc tag), numbered from 1."""
    for n, disc in enumerate(discs, start=1):
        track(f"NIN/The Slip/{n:02} - Song {n}.mp3", title=f"Song {n}", artist="NIN", track=n,
              disc=disc, album="The Slip", album_artist="NIN", year=2008)  # fmt: skip


def _low_hum(make, **tags):
    tags = {"track": 7, **tags}
    make("Quiet Room/Hum Sessions/01 - Low Hum.mp3", title="Low Hum", artist="Quiet Room",
          album="Hum Sessions", album_artist="Quiet Room", **tags)  # fmt: skip


async def _move_low_hum(client) -> dict:
    await scan_library()
    slip = await _album_id(client, "The Slip")
    track_id = await _track_id(client, await _album_id(client, "Hum Sessions"))
    return await _move(client, track_id, slip)


@pytest.mark.parametrize(
    ("own", "target", "written"),
    [
        (None, (1, 1), 1),  # no disc tag: takes the album's
        (2, (1, 1), 1),  # a different disc: replaced
        (2, (None, None), None),  # an album with no disc tags at all: cleared
        (2, (None, 1), 1),  # blank and disc 1 are one disc: the numbered one
        (None, (1, None), 1),
    ],
)
async def test_into_a_single_disc_album_the_track_takes_its_disc(
    client, track, music, own, target, written
):
    _slip(track, *target)
    _low_hum(track, disc=own)

    preview = await _move_low_hum(client)

    assert preview["warnings"] == []
    assert read_tags(music / "NIN/The Slip/07 - Low Hum.mp3").disc == written


@pytest.mark.parametrize("own", [None, 2])
async def test_the_taken_warning_compares_the_disc_the_track_will_have(client, track, own):
    # Low Hum, track 1, joins The Slip's disc 1, where track 1 is taken.
    _slip(track, 1)
    _low_hum(track, track=1, disc=own)

    preview = await _move_low_hum(client)

    assert preview["warnings"] == ["Track 1 is already taken in “The Slip”."]


async def test_into_a_multi_disc_album_a_track_without_a_disc_keeps_none_and_warns(
    client, track, music
):
    _slip(track, 1, 2)
    _low_hum(track)

    preview = await _move_low_hum(client)

    assert preview["warnings"] == [
        "“Low Hum” has no disc number, so Navidrome will show it as Disc 0 in “The Slip”. "
        "Set one in the track's Disc field after the move."
    ]
    assert read_tags(music / "NIN/The Slip/07 - Low Hum.mp3").disc is None


async def test_into_a_multi_disc_album_a_track_keeps_its_own_disc(client, track, music):
    # The Slip: track 1 on disc 1, track 2 on disc 2, so disc 2 has no track 1 to clash with.
    _slip(track, 1, 2)
    _low_hum(track, track=1, disc=2)

    preview = await _move_low_hum(client)

    assert preview["warnings"] == []
    assert read_tags(music / "NIN/The Slip/01 - Low Hum.mp3").disc == 2
