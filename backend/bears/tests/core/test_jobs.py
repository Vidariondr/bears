"""The job queue: lanes so a long job doesn't hold up others, resuming jobs a stop interrupted,
progress and cancel."""

import asyncio

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core import jobs as jobs_module
from bears.core.db import make_engine
from bears.core.jobs import JobCancelled, JobQueue, current_job
from bears.core.models import Base, Job


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    # A file database: lanes run jobs at the same time, each in its own connection.
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(jobs_module, "async_session", maker)
    yield maker
    await engine.dispose()


async def _status(session_maker, job_id: str) -> str:
    async with session_maker() as session:
        return (await session.get(Job, job_id)).status


# Generous: waits return as soon as the condition holds, so only a real hang pays the full
# limit, and parallel pre-commit hooks can slow a passing job well past a few seconds.
WAIT_LIMIT = 30.0


async def _wait_for(condition, timeout: float = WAIT_LIMIT) -> None:
    async with asyncio.timeout(timeout):
        while not await condition():
            await asyncio.sleep(0.01)


async def test_a_long_job_in_its_own_lane_does_not_delay_a_queued_job(session_maker):
    release_scan = asyncio.Event()
    matched = []

    async def long_scan(payload: dict) -> None:
        await release_scan.wait()

    async def match(payload: dict) -> None:
        matched.append(payload["n"])

    queue = JobQueue()
    queue.register("library.scan", long_scan, lane="library.scan")
    queue.register("importer.match", match)
    scan_id = await queue.enqueue("library.scan", {})
    match_id = await queue.enqueue("importer.match", {"n": 1})

    await queue.start(poll_interval=0.01)
    try:
        # The lanes start together, so the match may finish before the scan's lane has marked
        # it running; what matters is that the match finishes while the scan still runs.
        await _wait_for(lambda: _is(session_maker, scan_id, "running"))
        await _wait_for(lambda: _is(session_maker, match_id, "done"))
        assert matched == [1]
        assert await _status(session_maker, scan_id) == "running"
        release_scan.set()
        await _wait_for(lambda: _is(session_maker, scan_id, "done"))
    finally:
        await queue.stop()


async def _is(session_maker, job_id: str, status: str) -> bool:
    return await _status(session_maker, job_id) == status


async def test_a_job_left_running_is_requeued_at_startup(session_maker):
    async with session_maker() as session:
        session.add(Job(id="j1", type="importer.match", status="running", payload="{}"))
        await session.commit()
    ran = []

    async def match(payload: dict) -> None:
        ran.append(True)

    queue = JobQueue()
    queue.register("importer.match", match)
    await queue.start(poll_interval=0.01)
    try:
        await _wait_for(lambda: _is(session_maker, "j1", "done"))
    finally:
        await queue.stop()
    assert ran == [True]


async def test_a_running_job_reports_progress_and_can_be_cancelled(session_maker):
    reported = asyncio.Event()

    async def long_job(payload: dict) -> None:
        job = current_job()
        job.report(3, 10, "3 / 10 files")
        reported.set()
        while True:
            if job.cancelled:
                raise JobCancelled
            await asyncio.sleep(0.01)

    queue = JobQueue()
    queue.register("library.scan", long_job, lane="library.scan")
    job_id = await queue.enqueue("library.scan", {})
    await queue.start(poll_interval=0.01)
    try:
        async with asyncio.timeout(WAIT_LIMIT):
            await reported.wait()
        progress = queue.progress(job_id)
        assert (progress.done, progress.total, progress.text) == (3, 10, "3 / 10 files")

        assert queue.cancel(job_id)
        await _wait_for(lambda: _is(session_maker, job_id, "cancelled"))
        assert queue.progress(job_id) is None
    finally:
        await queue.stop()


async def test_a_held_job_type_stays_queued_while_other_jobs_run(session_maker):
    """A disabled module's jobs wait for it to be enabled again instead of failing for want of
    a handler."""
    ran = []

    async def match(payload: dict) -> None:
        ran.append(payload["n"])

    queue = JobQueue()
    queue.hold("discovery.refresh", "importer.accept_album")
    queue.register("importer.match", match)
    held_id = await queue.enqueue("discovery.refresh", {})
    other_held_id = await queue.enqueue("importer.accept_album", {})
    match_id = await queue.enqueue("importer.match", {"n": 1})
    await queue.start(poll_interval=0.01)
    try:
        await _wait_for(lambda: _is(session_maker, match_id, "done"))
        await asyncio.sleep(0.05)  # a few more polls
    finally:
        await queue.stop()

    assert ran == [1]
    assert await _status(session_maker, held_id) == "queued"
    assert await _status(session_maker, other_held_id) == "queued"
