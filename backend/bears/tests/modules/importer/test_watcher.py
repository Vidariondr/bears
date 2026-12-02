import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.jobs import JobQueue
from bears.core.models import Base
from bears.modules.importer import watcher as watcher_module
from bears.modules.importer.models import PendingImport
from bears.modules.importer.watcher import ImportWatcher


@pytest.fixture
async def session_maker():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    yield maker
    await engine.dispose()


async def _seed(session_maker, pending: PendingImport) -> None:
    async with session_maker() as session:
        session.add(pending)
        await session.commit()


async def test_poll_marks_row_missing_when_source_file_deleted(
    monkeypatch, tmp_path, session_maker
) -> None:
    monkeypatch.setattr(watcher_module, "async_session", session_maker)
    monkeypatch.setattr(watcher_module.settings, "import_dir", tmp_path)

    # Simulate a file the watcher already matched, then the user deleted by hand — the
    # PendingImport row outlives the file on disk.
    deleted_path = tmp_path / "gone.flac"
    await _seed(
        session_maker,
        PendingImport(id="p1", source_path=str(deleted_path), status="needs_review"),
    )

    await ImportWatcher(JobQueue()).poll_once()

    async with session_maker() as session:
        row = await session.get(PendingImport, "p1")
        assert row.status == "missing"


async def test_poll_leaves_row_alone_when_source_file_still_present(
    monkeypatch, tmp_path, session_maker
) -> None:
    monkeypatch.setattr(watcher_module, "async_session", session_maker)
    monkeypatch.setattr(watcher_module.settings, "import_dir", tmp_path)

    present_path = tmp_path / "still-here.flac"
    present_path.write_bytes(b"fake-audio")
    await _seed(
        session_maker,
        PendingImport(id="p2", source_path=str(present_path), status="needs_review"),
    )

    await ImportWatcher(JobQueue()).poll_once()

    async with session_maker() as session:
        row = await session.get(PendingImport, "p2")
        assert row.status == "needs_review"


async def test_poll_does_not_touch_terminal_status_rows(monkeypatch, tmp_path, session_maker) -> None:
    monkeypatch.setattr(watcher_module, "async_session", session_maker)
    monkeypatch.setattr(watcher_module.settings, "import_dir", tmp_path)

    deleted_path = tmp_path / "already-rejected.flac"
    await _seed(
        session_maker,
        PendingImport(id="p3", source_path=str(deleted_path), status="rejected"),
    )

    await ImportWatcher(JobQueue()).poll_once()

    async with session_maker() as session:
        row = await session.get(PendingImport, "p3")
        assert row.status == "rejected"
