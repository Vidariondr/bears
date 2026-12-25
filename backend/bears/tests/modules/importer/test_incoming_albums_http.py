"""HTTP seam: the Importer page learns which Incoming tracks make which Incoming album."""

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.modules.importer import router as importer_router_module
from bears.modules.importer.models import IncomingAlbum, PendingImport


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

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.import_dir = import_dir  # type: ignore[attr-defined]
        c.session_maker = maker  # type: ignore[attr-defined]
        yield c
    await engine.dispose()


async def _seed(client, *rows) -> None:
    async with client.session_maker() as s:
        s.add_all(rows)
        await s.commit()


def _track(client, pending_id: str, name: str, album: str | None, status="error"):
    # "error" rows skip the file reads a row awaiting review does.
    return PendingImport(
        id=pending_id,
        source_path=str(client.import_dir / name),
        status=status,
        incoming_album_id=album,
    )


async def test_albums_list_each_incoming_album_with_its_folder_and_members(client) -> None:
    folder = client.import_dir / "Pixies" / "Doolittle"
    await _seed(
        client,
        IncomingAlbum(id="a1", folder=str(folder)),
        _track(client, "p1", "Pixies/Doolittle/01.flac", "a1"),
        _track(client, "p2", "Pixies/Doolittle/02.flac", "a1"),
        _track(client, "p3", "loose.mp3", None),
    )

    resp = await client.get("/api/importer/albums")

    assert resp.status_code == 200
    assert resp.json() == [{"id": "a1", "folder": "Pixies/Doolittle", "member_ids": ["p1", "p2"]}]
    pending = {
        row["id"]: row["incoming_album_id"]
        for row in (await client.get("/api/importer/pending")).json()
    }
    assert pending == {"p1": "a1", "p2": "a1", "p3": None}


async def test_an_incoming_album_left_with_one_member_in_flight_is_not_listed(client) -> None:
    await _seed(
        client,
        IncomingAlbum(id="a1", folder=str(client.import_dir / "Doolittle")),
        _track(client, "p1", "Doolittle/01.flac", "a1"),
        _track(client, "p2", "Doolittle/02.flac", "a1", status="accepted"),
    )

    assert (await client.get("/api/importer/albums")).json() == []


async def test_handled_members_are_left_out_of_an_incoming_album(client) -> None:
    await _seed(
        client,
        IncomingAlbum(id="a1", folder=str(client.import_dir / "Doolittle")),
        _track(client, "p1", "Doolittle/01.flac", "a1"),
        _track(client, "p2", "Doolittle/02.flac", "a1", status="rejected"),
        _track(client, "p3", "Doolittle/03.flac", "a1", status="scanning"),
    )

    [album] = (await client.get("/api/importer/albums")).json()

    assert album["member_ids"] == ["p1", "p3"]
