import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.jobs import JobQueue
from bears.core.models import Base
from bears.main import app
from bears.modules.discovery import playlists as playlists_module


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, playlists_module):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
def queue():
    fresh = JobQueue()
    playlists_module.register_refresh_job(fresh)
    # Not monkeypatch: Starlette's State keeps its attributes in a dict monkeypatch can't restore.
    before = app.state.job_queue
    app.state.job_queue = fresh
    yield fresh
    app.state.job_queue = before


@pytest.fixture
async def client(session_maker, queue):
    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)
