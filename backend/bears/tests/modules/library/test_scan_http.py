"""The Library scan through the library module's HTTP endpoints: request one, read its state."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core import jobs as jobs_module
from bears.core.db import make_engine
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app, job_queue


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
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
async def client(session_maker):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _drain_jobs() -> None:
    while await job_queue._run_once():
        pass


async def test_a_requested_scan_runs_once_and_reports_what_it_found(
    client, music, audio_file
) -> None:
    write_tags(audio_file("mp3", dest=music / "Pixies/Doolittle/01.mp3"), TrackTags(title="Tame"))
    (music / "Pixies/Doolittle/02.mp3").write_bytes(b"not audio")

    before = (await client.get("/api/library/scan")).json()
    assert (before["running"], before["first_scan_done"]) == (False, False)

    first = (await client.post("/api/library/scan", json={"full": False})).json()
    again = (await client.post("/api/library/scan", json={"full": True})).json()
    assert first["started"] and not again["started"]
    assert again["job_id"] == first["job_id"]
    assert (await client.get("/api/library/scan")).json()["running"]

    await _drain_jobs()
    state = (await client.get("/api/library/scan")).json()

    assert state["running"] is False
    assert state["first_scan_done"] is True
    assert (state["added"], state["removed"], state["changed"]) == (1, 0, 0)
    assert state["unreadable_paths"] == [str(music / "Pixies/Doolittle/02.mp3")]
    # With its zone, so the browser shows it in local time rather than reading UTC as local.
    assert state["finished_at"].endswith(("Z", "+00:00"))
