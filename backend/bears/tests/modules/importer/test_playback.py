"""Playback endpoint, tested at the HTTP seam: a real (tiny) audio file in a temp import
folder, served by Incoming track id."""

import io
import wave

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.modules.importer import router as importer_router_module
from bears.modules.importer.models import PendingImport


def _tiny_wav() -> bytes:
    """~0.1s of 8kHz mono silence: a real, playable WAV file."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(8000)
        w.writeframes(b"\x80" * 800)
    return buf.getvalue()


@pytest.fixture
async def client(tmp_path, monkeypatch):
    import_dir = tmp_path / "import"
    import_dir.mkdir()
    monkeypatch.setattr(importer_router_module.settings, "import_dir", import_dir)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def _session():
        async with maker() as s:
            yield s

    app = FastAPI()
    app.include_router(importer_router_module.router)
    app.dependency_overrides[get_session] = _session

    audio = _tiny_wav()
    source_path = import_dir / "Some Artist - Some Song.wav"
    source_path.write_bytes(audio)
    async with maker() as s:
        s.add(PendingImport(id="p1", source_path=str(source_path), status="needs_review"))
        await s.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        c.audio = audio  # type: ignore[attr-defined]
        c.session_maker = maker  # type: ignore[attr-defined]
        yield c
    await engine.dispose()


async def test_streams_whole_incoming_track_with_audio_content_type(client):
    resp = await client.get("/api/importer/pending/p1/audio")

    assert resp.status_code == 200
    assert resp.headers["content-type"] == "audio/wav"
    assert resp.headers["accept-ranges"] == "bytes"
    assert resp.content == client.audio


async def test_range_request_returns_partial_content_for_seeking(client):
    resp = await client.get("/api/importer/pending/p1/audio", headers={"Range": "bytes=100-199"})

    assert resp.status_code == 206
    total = len(client.audio)
    assert resp.headers["content-range"] == f"bytes 100-199/{total}"
    assert resp.content == client.audio[100:200]


async def test_unknown_incoming_track_id_is_404(client):
    resp = await client.get("/api/importer/pending/nope/audio")

    assert resp.status_code == 404


async def test_never_serves_a_file_outside_the_import_folder(client, tmp_path):
    outside = tmp_path / "secret.wav"
    outside.write_bytes(b"not for you")
    async with client.session_maker() as s:
        s.add(PendingImport(id="p2", source_path=str(outside), status="needs_review"))
        await s.commit()

    resp = await client.get("/api/importer/pending/p2/audio")

    assert resp.status_code == 404
