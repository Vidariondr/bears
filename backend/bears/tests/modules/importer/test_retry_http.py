"""Retry on an errored Incoming track, exercised through the importer HTTP endpoints."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.models import Base
from bears.main import app, job_queue
from bears.modules.importer import matcher as matcher_module
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import TrackCandidate
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource


@pytest.fixture
async def session_maker(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def _get_session():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_session] = _get_session
    monkeypatch.setattr(jobs_module, "async_session", maker)
    monkeypatch.setattr(matcher_module, "async_session", maker)
    yield maker
    app.dependency_overrides.pop(get_session, None)
    await engine.dispose()


@pytest.fixture
async def client(session_maker):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _seed(
    session_maker, tmp_path, status: str, error: str | None = None, matching_step: str | None = None
) -> None:
    source = tmp_path / "track.mp3"
    source.write_bytes(b"fake-audio")
    async with session_maker() as session:
        session.add(
            PendingImport(
                id="p1",
                source_path=str(source),
                status=status,
                error=error,
                matching_step=matching_step,
            )
        )
        await session.commit()


async def _drain_jobs() -> None:
    while await job_queue._run_once():
        pass


async def test_retry_on_errored_incoming_track_rematches_it(
    tmp_path, session_maker, client, candidate_sources
) -> None:
    await _seed(
        session_maker,
        tmp_path,
        "error",
        "AcoustID lookup timed out",
        matching_step="acoustid_lookup",
    )
    hit = TrackCandidate(source="acoustid+musicbrainz", confidence=0.9, title="Wave of Mutilation")
    candidate_sources(identify=[FakeCandidateSource(identify_results=[hit])])

    response = await client.post("/api/importer/pending/p1/retry")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "scanning"
    assert body["error"] is None
    assert body["matching_step"] is None

    await _drain_jobs()

    after = (await client.get("/api/importer/pending/p1")).json()
    assert after["status"] == "needs_review"
    assert after["candidates"][0]["title"] == "Wave of Mutilation"


@pytest.mark.parametrize("status", ["needs_review", "scanning", "accepted", "rejected"])
async def test_retry_is_refused_for_non_errored_incoming_track(
    tmp_path, session_maker, client, status
) -> None:
    await _seed(session_maker, tmp_path, status)

    response = await client.post("/api/importer/pending/p1/retry")

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "status" not in detail  # no status values or GLOSSARY terms in user-facing copy
    assert "Incoming" not in detail
    assert (await client.get("/api/importer/pending/p1")).json()["status"] == status
    assert not await job_queue._run_once()


async def test_retry_on_unknown_incoming_track_is_404(session_maker, client) -> None:
    response = await client.post("/api/importer/pending/nope/retry")
    assert response.status_code == 404
