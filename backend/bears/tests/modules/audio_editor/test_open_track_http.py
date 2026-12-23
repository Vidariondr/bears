"""Opening a Library track in the Audio editor over HTTP: what the header shows, whether it can
be edited (not while it has a Pending move), and the whole-track waveform's peaks."""

from array import array

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import register_file, scan_library
from bears.core.library import scan as scan_module
from bears.core.library_edits import Edit, FileChange, apply, moves
from bears.core.library_edits import audio as handoff_module
from bears.core.library_edits import engine as engine_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app
from bears.tests.core.test_library_edits import FakeNavidrome


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, scan_module, engine_module, moves, handoff_module):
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
def navidrome(music, http_wire, monkeypatch):
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "admin")
    monkeypatch.setattr(scan_module.settings, "navidrome_password", "secret")
    fake = FakeNavidrome()
    http_wire.respond(fake)
    return fake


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
def song(music, tone_file):
    """A 3-second tone in the Library as Pixies' song `title`, scanned; returns (id, path)."""

    async def _make(ext: str = "flac", volume: float = 1.0, title: str = "Debaser"):
        path = tone_file(ext, volume, dest=music / f"Pixies/Doolittle/{title}.{ext}")
        write_tags(path, TrackTags(title=title, artist="Pixies", album="Doolittle",
                                   musicbrainz_releasetrackid=f"rt-{title}"))  # fmt: skip
        await scan_library()
        return await register_file(path), path

    return _make


async def test_opening_an_editable_track_shows_what_it_is(client, song):
    track_id, _ = await song("flac")

    response = await client.get(f"/api/audio-editor/tracks/{track_id}")

    assert response.status_code == 200
    body = response.json()
    assert (body["title"], body["artist"], body["format"]) == ("Debaser", "Pixies", "flac")
    assert (body["sample_rate"], body["channels"]) == (44100, 1)
    assert body["length"] == pytest.approx(3.0, abs=0.05)
    assert body["bitrate"] > 0
    assert (body["editable"], body["reason"]) == (True, None)


async def test_an_unknown_track_is_404(client):
    response = await client.get("/api/audio-editor/tracks/999")

    assert response.status_code == 404


async def test_a_track_with_a_pending_move_isnt_editable_and_says_why(client, song, navidrome):
    track_id, _ = await song("mp3")
    navidrome.scanning = True
    retitle = FileChange(track_id, TrackTags(title="Debaser (Live)"), relayout=True)
    await apply(Edit("Edit track", (retitle,)))

    body = (await client.get(f"/api/audio-editor/tracks/{track_id}")).json()

    assert body["editable"] is False
    assert body["reason"] == "Waiting for Navidrome to rescan"


async def _peaks(client, track_id: int) -> list[int]:
    response = await client.get(f"/api/audio-editor/tracks/{track_id}/peaks")
    assert response.status_code == 200
    return list(array("b", response.content))


async def test_peaks_come_at_100_pairs_per_second_of_audio(client, song):
    track_id, _ = await song("mp3")

    values = await _peaks(client, track_id)

    assert len(values) % 2 == 0
    assert len(values) // 2 == pytest.approx(300, abs=5)  # a 3-second tone
    mins, maxes = values[0::2], values[1::2]
    assert all(lo <= hi for lo, hi in zip(mins, maxes, strict=True))


async def test_a_louder_track_has_larger_peaks(client, song):
    quiet_id, _ = await song("flac", volume=0.1, title="Quiet")
    loud_id, _ = await song("flac", volume=0.8, title="Loud")

    quiet, loud = await _peaks(client, quiet_id), await _peaks(client, loud_id)

    assert max(loud) > 3 * max(quiet)
    assert min(loud) < 3 * min(quiet) < 0


async def test_peaks_of_an_unknown_track_are_404(client):
    response = await client.get("/api/audio-editor/tracks/999/peaks")

    assert response.status_code == 404
