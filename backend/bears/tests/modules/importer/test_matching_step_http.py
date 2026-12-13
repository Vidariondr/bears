"""HTTP seam: an Incoming track's current matching step, as the review page sees it."""

import asyncio

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from bears.core.db import get_session
from bears.core.models import Base
from bears.main import app
from bears.modules.importer import matcher
from bears.modules.importer.models import PendingImport


@pytest.fixture
async def maker(monkeypatch, tmp_path):
    # StaticPool: the match job and the HTTP request use separate sessions on one in-memory DB.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def _get_session():
        async with maker() as s:
            yield s

    monkeypatch.setattr(matcher, "async_session", maker)
    monkeypatch.setattr(matcher.settings, "library_dir", tmp_path / "library")
    monkeypatch.setattr(matcher.settings, "acoustid_api_key", "")
    app.dependency_overrides[get_session] = _get_session
    yield maker
    app.dependency_overrides.pop(get_session, None)
    await engine.dispose()


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _seed(maker, tmp_path) -> str:
    source = tmp_path / "import" / "Pixies - Wave of Mutilation.mp3"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"not-really-audio")
    async with maker() as s:
        s.add(PendingImport(id="p1", source_path=str(source), status="scanning"))
        await s.commit()
    return str(source)


class _Gate:
    """A fake metadata API call that parks until released, so the test can look mid-match."""

    def __init__(self, result: dict) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.result = result

    async def __call__(self, _query: str) -> dict:
        self.entered.set()
        await self.release.wait()
        return self.result


async def _step(client) -> str | None:
    response = await client.get("/api/importer/pending/p1")
    assert response.status_code == 200
    return response.json()["matching_step"]


async def test_incoming_track_reports_its_matching_step_until_matching_finishes(maker, client, tmp_path, monkeypatch):
    source = await _seed(maker, tmp_path)
    itunes = _Gate({"results": []})
    deezer = _Gate({"data": []})
    monkeypatch.setattr(matcher.itunes_api, "search", itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", deezer)

    job = asyncio.create_task(matcher.run_match_job({"pending_import_id": "p1", "source_path": source}))

    # AcoustID is unconfigured, so the first step shown is the iTunes search, never fingerprinting.
    await asyncio.wait_for(itunes.entered.wait(), 2)
    assert await _step(client) == "itunes_search"

    itunes.release.set()
    await asyncio.wait_for(deezer.entered.wait(), 2)
    assert await _step(client) == "deezer_search"

    deezer.release.set()
    await asyncio.wait_for(job, 2)
    body = (await client.get("/api/importer/pending/p1")).json()
    assert body["status"] == "needs_review"
    assert body["matching_step"] is None


async def test_fingerprinting_and_acoustid_steps_shown_when_acoustid_configured(maker, client, tmp_path, monkeypatch):
    source = await _seed(maker, tmp_path)
    monkeypatch.setattr(matcher.settings, "acoustid_api_key", "key")
    fingerprint = asyncio.Event()
    release_fingerprint = asyncio.Event()
    acoustid = _Gate({"results": []})

    def _fake_fingerprint(_path):
        # Runs in a worker thread; hop back to the loop to signal, then block until released.
        loop.call_soon_threadsafe(fingerprint.set)
        asyncio.run_coroutine_threadsafe(release_fingerprint.wait(), loop).result()
        return 10, "FP"

    async def _lookup(fp, _duration):
        return await acoustid(fp)

    loop = asyncio.get_running_loop()
    monkeypatch.setattr(matcher, "_fingerprint_file", _fake_fingerprint)
    monkeypatch.setattr(matcher.acoustid_api, "lookup_fingerprint", _lookup)
    itunes = _Gate({"results": []})
    itunes.release.set()
    deezer = _Gate({"data": []})
    deezer.release.set()
    monkeypatch.setattr(matcher.itunes_api, "search", itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", deezer)

    job = asyncio.create_task(matcher.run_match_job({"pending_import_id": "p1", "source_path": source}))

    await asyncio.wait_for(fingerprint.wait(), 2)
    assert await _step(client) == "fingerprinting"
    release_fingerprint.set()

    await asyncio.wait_for(acoustid.entered.wait(), 2)
    assert await _step(client) == "acoustid_lookup"
    acoustid.release.set()

    await asyncio.wait_for(job, 2)
    assert await _step(client) is None


async def test_matching_step_cleared_when_matching_errors(maker, client, tmp_path, monkeypatch):
    source = await _seed(maker, tmp_path)
    itunes = _Gate({"results": []})
    deezer = _Gate({"data": []})
    deezer.release.set()
    monkeypatch.setattr(matcher.itunes_api, "search", itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", deezer)

    def _boom(*_args, **_kwargs):
        raise RuntimeError("tags-only fallback failed")

    monkeypatch.setattr(matcher, "_tags_only_candidate", _boom)

    job = asyncio.create_task(matcher.run_match_job({"pending_import_id": "p1", "source_path": source}))
    await asyncio.wait_for(itunes.entered.wait(), 2)
    assert await _step(client) == "itunes_search"
    itunes.release.set()

    await asyncio.wait_for(job, 2)
    body = (await client.get("/api/importer/pending/p1")).json()
    assert body["status"] == "error"
    assert body["matching_step"] is None
