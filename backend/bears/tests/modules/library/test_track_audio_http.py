"""Streaming a Library track for the floating preview player: whole file, Range requests for
seeking, and 404 for a track whose file is gone or lies outside the music folder."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import models as library_models
from bears.core.library import register_file
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app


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
def music(tmp_path, monkeypatch):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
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
async def song(music, audio_file, session_maker):
    path = audio_file("mp3", dest=music / "Pixies" / "Doolittle" / "01 Debaser.mp3")
    write_tags(path, TrackTags(title="Debaser", artist="Pixies", album="Doolittle"))
    track_id = await register_file(path)
    assert track_id is not None
    return track_id, path


async def test_streams_a_library_track_with_its_audio_content_type(client, song) -> None:
    track_id, path = song

    response = await client.get(f"/api/library/tracks/{track_id}/audio")

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.content == path.read_bytes()


async def test_range_request_returns_partial_content_for_seeking(client, song) -> None:
    track_id, path = song
    audio = path.read_bytes()

    response = await client.get(
        f"/api/library/tracks/{track_id}/audio", headers={"Range": "bytes=100-199"}
    )

    assert response.status_code == 206
    assert response.headers["content-range"] == f"bytes 100-199/{len(audio)}"
    assert response.content == audio[100:200]


async def test_a_track_whose_file_vanished_is_404(client, song) -> None:
    track_id, path = song
    path.unlink()

    response = await client.get(f"/api/library/tracks/{track_id}/audio")

    assert response.status_code == 404


async def test_an_unknown_track_id_is_404(client) -> None:
    response = await client.get("/api/library/tracks/999/audio")

    assert response.status_code == 404


async def test_never_serves_a_file_outside_the_music_folder(client, song, tmp_path,
                                                            session_maker) -> None:  # fmt: skip
    track_id, _ = song
    outside = tmp_path / "secret.mp3"
    outside.write_bytes(b"not for you")
    async with session_maker() as s:
        row = await s.get(library_models.LibraryTrack, track_id)
        row.path = str(outside)
        await s.commit()

    response = await client.get(f"/api/library/tracks/{track_id}/audio")

    assert response.status_code == 404
