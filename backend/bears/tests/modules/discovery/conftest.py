import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.core.models import Base
from bears.main import app
from bears.modules.discovery import listenbrainz_check


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, listenbrainz_check):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
def queue():
    fresh = JobQueue()
    listenbrainz_check.register_refresh_job(fresh)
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


class FakeDownloader:
    """The `download.request` handler: remembers each payload; fails while `failing`. It stands in
    for the downloader's real one because these tests check the request side (what each job
    carries, a failed job); `tests/modules/downloader/` follows requests to the import folder."""

    def __init__(self) -> None:
        self.payloads: list[dict] = []
        self.failing = False

    async def __call__(self, payload: dict) -> None:
        self.payloads.append(payload)
        if self.failing:
            raise RuntimeError("nothing found on Soulseek")


@pytest.fixture
def downloader(queue, session_maker, monkeypatch):
    """Something fulfils Download requests: a fake `download.request` handler on the queue, which
    is watched for failed download jobs (each marks its request failed)."""
    monkeypatch.setattr(download_requests, "async_session", session_maker)
    monkeypatch.setattr(download_requests, "_queue", None)
    download_requests.register_download_requests(queue)
    fake = FakeDownloader()
    queue.register(download_requests.DOWNLOAD_JOB, fake)
    return fake
