"""HTTP seam: an Incoming track's current matching step, as the review page sees it."""

import asyncio

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from bears.config import settings
from bears.core.db import get_session
from bears.core.models import Base
from bears.main import app
from bears.modules.importer import matcher
from bears.modules.importer.models import PendingImport
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource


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
    monkeypatch.setattr(settings, "library_dir", tmp_path / "library")
    app.dependency_overrides[get_session] = _get_session
    yield maker
    app.dependency_overrides.pop(get_session, None)
    await engine.dispose()


@pytest.fixture
async def client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def _seed(maker, tmp_path) -> str:
    source = tmp_path / "import" / "Pixies - Wave of Mutilation.mp3"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"not-really-audio")
    async with maker() as s:
        s.add(PendingImport(id="p1", source_path=str(source), status="scanning"))
        await s.commit()
    return str(source)


async def _step(client) -> str | None:
    response = await client.get("/api/importer/pending/p1")
    assert response.status_code == 200
    return response.json()["matching_step"]


async def test_incoming_track_reports_its_matching_step_until_matching_finishes(
    maker, client, tmp_path, candidate_sources
):
    source = await _seed(maker, tmp_path)
    itunes = FakeCandidateSource(steps=["itunes_search"], hold=True)
    deezer = FakeCandidateSource(steps=["deezer_search"], hold=True)
    # The identify source runs no step (as AcoustID when unconfigured), so it never shows up.
    candidate_sources(identify=[FakeCandidateSource()], match_search=[itunes, deezer])

    job = asyncio.create_task(
        matcher.run_match_job({"pending_import_id": "p1", "source_path": source})
    )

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


async def test_identify_steps_shown_before_text_search(maker, client, tmp_path, candidate_sources):
    source = await _seed(maker, tmp_path)
    identify = FakeCandidateSource(steps=["fingerprinting", "acoustid_lookup"], hold=True)
    itunes = FakeCandidateSource(steps=["itunes_search"], hold=True)
    candidate_sources(identify=[identify], match_search=[itunes])

    job = asyncio.create_task(
        matcher.run_match_job({"pending_import_id": "p1", "source_path": source})
    )

    await asyncio.wait_for(identify.entered.wait(), 2)
    assert await _step(client) == "acoustid_lookup"
    assert not itunes.entered.is_set()
    identify.release.set()

    await asyncio.wait_for(itunes.entered.wait(), 2)
    assert await _step(client) == "itunes_search"
    itunes.release.set()

    await asyncio.wait_for(job, 2)
    assert await _step(client) is None


async def test_failing_sources_still_leave_the_track_needing_review(
    maker, client, tmp_path, candidate_sources
):
    source = await _seed(maker, tmp_path)
    candidate_sources(
        identify=[FakeCandidateSource(fail=True)],
        match_search=[FakeCandidateSource(fail=True), FakeCandidateSource(fail=True)],
    )

    await matcher.run_match_job({"pending_import_id": "p1", "source_path": source})

    body = (await client.get("/api/importer/pending/p1")).json()
    assert body["status"] == "needs_review"
    assert body["error"] is None


async def test_matching_step_cleared_when_matching_errors(
    maker, client, tmp_path, monkeypatch, candidate_sources
):
    source = await _seed(maker, tmp_path)
    itunes = FakeCandidateSource(steps=["itunes_search"], hold=True)
    candidate_sources(match_search=[itunes])

    def _boom(*_args, **_kwargs):
        raise RuntimeError("tags-only fallback failed")

    monkeypatch.setattr(matcher, "_tags_only_candidate", _boom)

    job = asyncio.create_task(
        matcher.run_match_job({"pending_import_id": "p1", "source_path": source})
    )
    await asyncio.wait_for(itunes.entered.wait(), 2)
    assert await _step(client) == "itunes_search"
    itunes.release.set()

    await asyncio.wait_for(job, 2)
    body = (await client.get("/api/importer/pending/p1")).json()
    assert body["status"] == "error"
    assert body["matching_step"] is None
