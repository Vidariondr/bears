"""HTTP seam: an Incoming track awaiting review says how long its file is, for the single-track
panel's band ("artist · format · length")."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router


@pytest.fixture
async def maker():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def client(maker):
    app = FastAPI()
    app.include_router(importer_router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def _seed(maker, path, status: str = "needs_review") -> None:
    async with maker() as s:
        s.add(
            PendingImport(
                id="p1", source_path=str(path), status=status, candidates_json=json.dumps([])
            )
        )
        await s.commit()


async def test_an_incoming_track_awaiting_review_has_its_file_length(
    maker, client, tone_file
) -> None:
    await _seed(maker, tone_file("flac"))

    body = (await client.get("/api/importer/pending/p1")).json()

    assert body["length"] == pytest.approx(3.0, abs=0.1)


async def test_an_unreadable_file_has_no_length(maker, client, tmp_path) -> None:
    junk = tmp_path / "junk.mp3"
    junk.write_bytes(b"not audio")
    await _seed(maker, junk)

    body = (await client.get("/api/importer/pending/p1")).json()

    assert body["length"] is None
