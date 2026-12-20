"""HTTP seam: Reject moves the Incoming track's file into the rejected area, Undo brings it
back for review, and Recently handled lists what was rejected in the last 7 days."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.modules.importer import router as importer_router_module
from bears.modules.importer.models import PendingImport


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

    source = import_dir / "Some Artist - Wrong Song.mp3"
    source.write_bytes(b"fake-audio-bytes")
    async with maker() as s:
        s.add(
            PendingImport(
                id="p1",
                source_path=str(source),
                status="needs_review",
                candidates_json='[{"source": "itunes", "confidence": 0.9, "title": "Song"}]',
            )
        )
        await s.commit()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.import_dir = import_dir  # type: ignore[attr-defined]
        c.source = source  # type: ignore[attr-defined]
        c.session_maker = maker  # type: ignore[attr-defined]
        yield c
    await engine.dispose()


async def test_reject_moves_the_file_into_the_rejected_area(client):
    resp = await client.post("/api/importer/pending/p1/reject")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"
    assert not client.source.exists()
    rejected = client.import_dir / ".rejected" / "p1" / client.source.name
    assert body["rejected_path"] == str(rejected)
    assert rejected.read_bytes() == b"fake-audio-bytes"


async def test_undo_moves_the_file_back_and_makes_it_reviewable(client):
    await client.post("/api/importer/pending/p1/reject")

    resp = await client.post("/api/importer/pending/p1/undo-reject")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "needs_review"
    assert body["rejected_path"] is None
    assert body["candidates"][0]["title"] == "Song"
    assert client.source.read_bytes() == b"fake-audio-bytes"
    assert not (client.import_dir / ".rejected" / "p1").exists()


async def test_undo_is_refused_when_the_rejected_file_is_gone(client):
    resp = await client.post("/api/importer/pending/p1/reject")
    (client.import_dir / ".rejected" / "p1" / client.source.name).unlink()

    resp = await client.post("/api/importer/pending/p1/undo-reject")

    assert resp.status_code == 409
    _assert_plain(resp.json()["detail"])
    assert (await client.get("/api/importer/pending/p1")).json()["status"] == "rejected"


async def _set_status(client, status, error=None):
    async with client.session_maker() as s:
        row = await s.get(PendingImport, "p1")
        row.status = status
        row.error = error
        await s.commit()


@pytest.mark.parametrize("status", ["scanning", "accepted"])
async def test_reject_is_refused_unless_the_track_awaits_review_or_errored(client, status):
    await _set_status(client, status)

    resp = await client.post("/api/importer/pending/p1/reject")

    assert resp.status_code == 409
    _assert_plain(resp.json()["detail"])
    assert client.source.exists()
    assert (await client.get("/api/importer/pending/p1")).json()["status"] == status


async def test_reject_is_allowed_for_an_errored_track(client):
    await _set_status(client, "error", "AcoustID lookup timed out")

    resp = await client.post("/api/importer/pending/p1/reject")

    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    assert not client.source.exists()


async def test_reject_on_unknown_incoming_track_is_not_found(client):
    resp = await client.post("/api/importer/pending/nope/reject")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "This track is no longer waiting for review. Reload the page."


async def test_undo_is_refused_for_an_incoming_track_that_was_not_rejected(client):
    resp = await client.post("/api/importer/pending/p1/undo-reject")

    assert resp.status_code == 409
    _assert_plain(resp.json()["detail"])


def _assert_plain(detail: str) -> None:
    """A refusal the user reads: no internal status wording (CODING_STANDARDS.md; GLOSSARY terms
    are scripts/check-glossary-copy's job)."""
    assert "status" not in detail
    assert detail.endswith(".")


async def test_recently_handled_lists_rejections_from_the_last_7_days(client):
    async with client.session_maker() as s:
        s.add(
            PendingImport(
                id="old",
                source_path=str(client.import_dir / "old.mp3"),
                status="rejected",
                handled_at=datetime.now(UTC) - timedelta(days=8),
            )
        )
        s.add(
            PendingImport(
                id="waiting", source_path=str(client.import_dir / "w.mp3"), status="needs_review"
            )
        )
        await s.commit()
    await client.post("/api/importer/pending/p1/reject")

    resp = await client.get("/api/importer/handled")

    assert resp.status_code == 200
    assert [(t["id"], t["status"]) for t in resp.json()] == [("p1", "rejected")]
    assert resp.json()[0]["handled_at"] is not None
