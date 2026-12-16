"""Fixtures for the cover tests: an in-memory database, throwaway import/library/state folders,
cover URLs served from a dict, and the Incoming track of `scene.py`."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.covers import CoverImage, set_cover_fetcher, write_front_cover
from bears.core.db import get_session
from bears.core.models import Base
from bears.core.settings_store import set_setting
from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router
from bears.tests.modules.importer.covers.scene import CANDIDATES, FROM_DEEZER, FROM_ITUNES


@pytest.fixture
async def maker():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
def library_dir(tmp_path, monkeypatch):
    library = tmp_path / "library"
    library.mkdir()
    monkeypatch.setattr(service.settings, "library_dir", library)
    return library


@pytest.fixture
def import_dir(tmp_path, monkeypatch):
    folder = tmp_path / "import"
    folder.mkdir()
    monkeypatch.setattr(service.settings, "import_dir", folder)
    return folder


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    """Bears' own data folder (beside its database), where Chosen covers are stored."""
    folder = tmp_path / "state"
    folder.mkdir()
    monkeypatch.setattr(service.settings, "db_path", folder / "bears.db")
    return folder


@pytest.fixture(autouse=True)
def _no_navidrome(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


@pytest.fixture
def covers():
    """Cover URLs served from a dict, never the network; `requested` records what was fetched."""
    served = {
        "https://covers.test/itunes.jpg": FROM_ITUNES,
        "https://covers.test/deezer.jpg": FROM_DEEZER,
    }
    requested: list[str] = []

    async def fetch(url: str) -> bytes:
        requested.append(url)
        if url not in served:
            raise RuntimeError("404 Not Found")
        return served[url]

    set_cover_fetcher(fetch)
    yield served, requested
    set_cover_fetcher(None)


@pytest.fixture
async def client(maker, library_dir):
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


@pytest.fixture
def incoming(maker, import_dir, audio_file):
    """Seed one Incoming track awaiting review; pass embedded=bytes to give it an Embedded cover."""

    async def _seed(embedded: bytes | None = None):
        source = audio_file("mp3", import_dir / "track.mp3")
        write_tags(source, TrackTags(title="Old Title"))
        if embedded is not None:
            write_front_cover(source, CoverImage.from_bytes(embedded))
        async with maker() as s:
            s.add(
                PendingImport(
                    id="p1",
                    source_path=str(source),
                    status="needs_review",
                    candidates_json=json.dumps(CANDIDATES),
                )
            )
            await s.commit()
        return source

    return _seed


@pytest.fixture
async def file_mode(maker):
    async with maker() as s:
        await set_setting(s, "library.cover_art_mode", "file")
