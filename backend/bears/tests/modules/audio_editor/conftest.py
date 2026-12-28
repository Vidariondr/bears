"""Fixtures for the Audio editor's HTTP tests: a temporary Library with the edit engine wired to a
test database, a fake Navidrome, an HTTP client, and `song` to put a scanned tone in it."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import register_file, scan_library
from bears.core.library import scan as scan_module
from bears.core.library_edits import audio as handoff_module
from bears.core.library_edits import engine as engine_module
from bears.core.library_edits import moves
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app
from bears.tests.core.test_library_edits import FakeNavidrome


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, scan_module, engine_module, moves, handoff_module):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await moves.stop()
    await engine.dispose()


@pytest.fixture
def music(tmp_path, monkeypatch, session_maker):
    root = (tmp_path / "music").resolve()
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(scan_module.settings, "db_path", tmp_path / "state" / "bears.db")
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "")
    monkeypatch.setattr(moves, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(moves, "RETRY_SECONDS", 0.01)
    return root


@pytest.fixture
def navidrome(music, http_wire, monkeypatch):
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "admin")
    monkeypatch.setattr(scan_module.settings, "navidrome_url", "http://navidrome:4533")
    monkeypatch.setattr(scan_module.settings, "navidrome_password", "secret")
    fake = FakeNavidrome()
    http_wire.respond(fake)
    return fake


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
def song(music, tone_file):
    """A 3-second tone in the Library as Pixies' song `title`, scanned; returns (id, path)."""

    async def _make(ext: str = "flac", volume: float = 1.0, title: str = "Debaser"):
        path = tone_file(ext, volume, dest=music / f"Pixies/Doolittle/{title}.{ext}")
        write_tags(path, TrackTags(title=title, artist="Pixies", album="Doolittle",
                                   musicbrainz_releasetrackid=f"rt-{title}"))  # fmt: skip
        await scan_library()
        return await register_file(path), path

    return _make
