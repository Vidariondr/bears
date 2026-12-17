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


async def test_poll_does_not_touch_terminal_status_rows(
    monkeypatch, tmp_path, session_maker
) -> None:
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


async def _rows(session_maker) -> list[PendingImport]:
    from sqlalchemy import select

    async with session_maker() as session:
        return list((await session.execute(select(PendingImport))).scalars())


async def test_rejected_file_is_not_redetected(monkeypatch, tmp_path, session_maker) -> None:
    from bears.core import jobs as jobs_module
    from bears.modules.importer import service

    monkeypatch.setattr(watcher_module, "async_session", session_maker)
    monkeypatch.setattr(jobs_module, "async_session", session_maker)
    monkeypatch.setattr(watcher_module.settings, "import_dir", tmp_path)
    (tmp_path / "wrong-song.mp3").write_bytes(b"fake-audio")

    watcher = ImportWatcher(JobQueue())
    await watcher.poll_once()
    await watcher.poll_once()  # size settled -> Incoming track created
    [row] = await _rows(session_maker)

    async with session_maker() as session:
        (await session.get(PendingImport, row.id)).status = "needs_review"  # matching finished
        await session.commit()
        await service.reject_pending(session, row.id)

    for _ in range(3):
        await watcher.poll_once()

    rows = await _rows(session_maker)
    assert [(r.id, r.status) for r in rows] == [(row.id, "rejected")]


async def test_files_in_the_rejected_area_are_ignored(monkeypatch, tmp_path, session_maker) -> None:
    monkeypatch.setattr(watcher_module, "async_session", session_maker)
    monkeypatch.setattr(watcher_module.settings, "import_dir", tmp_path)
    rejected = tmp_path / ".rejected" / "abc" / "bad-rip.flac"
    rejected.parent.mkdir(parents=True)
    rejected.write_bytes(b"fake-audio")

    watcher = ImportWatcher(JobQueue())
    for _ in range(3):
        await watcher.poll_once()

    assert await _rows(session_maker) == []
    assert rejected.exists()


async def test_rejected_files_older_than_7_days_are_deleted(
    monkeypatch, tmp_path, session_maker
) -> None:
    import os
    import time

    monkeypatch.setattr(watcher_module, "async_session", session_maker)
    monkeypatch.setattr(watcher_module.settings, "import_dir", tmp_path)
    old = tmp_path / ".rejected" / "old" / "old.flac"
    recent = tmp_path / ".rejected" / "recent" / "recent.flac"
    for path in (old, recent):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"fake-audio")
    eight_days_ago = time.time() - 8 * 24 * 3600
    os.utime(old, (eight_days_ago, eight_days_ago))
    six_days_ago = time.time() - 6 * 24 * 3600
    os.utime(recent, (six_days_ago, six_days_ago))

    await ImportWatcher(JobQueue()).poll_once()

    assert not old.exists()
    assert not old.parent.exists()
    assert recent.exists()


async def test_chosen_covers_go_once_their_track_is_purged_or_gone(
    monkeypatch, tmp_path, session_maker
) -> None:
    import os
    import time

    from bears.core.covers import CoverImage
    from bears.modules.importer import chosen_cover

    import_dir = tmp_path / "import"
    monkeypatch.setattr(watcher_module, "async_session", session_maker)
    monkeypatch.setattr(watcher_module.settings, "import_dir", import_dir)
    monkeypatch.setattr(watcher_module.settings, "db_path", tmp_path / "state" / "bears.db")
    reviewing = import_dir / "reviewing.flac"
    purged = import_dir / ".rejected" / "purged" / "purged.flac"
    undoable = import_dir / ".rejected" / "undoable" / "undoable.flac"
    for path in (reviewing, purged, undoable):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fake-audio")
    eight_days_ago = time.time() - 8 * 24 * 3600
    os.utime(purged, (eight_days_ago, eight_days_ago))
    rows = [
        PendingImport(id="reviewing", source_path=str(reviewing), status="needs_review"),
        PendingImport(id="purged", source_path="x", status="rejected", rejected_path=str(purged)),
        PendingImport(
            id="undoable", source_path="y", status="rejected", rejected_path=str(undoable)
        ),
        PendingImport(id="deleted-by-hand", source_path="z", status="missing"),
    ]
    for row in rows:
        await _seed(session_maker, row)
    image = CoverImage.from_bytes(b"\xff\xd8\xff" + b"cover")
    for pending_id in ("reviewing", "purged", "undoable", "deleted-by-hand", "no-such-row"):
        chosen_cover.store(pending_id, image)

    await ImportWatcher(JobQueue()).poll_once()

    assert chosen_cover.stored_ids() == {"reviewing", "undoable"}
