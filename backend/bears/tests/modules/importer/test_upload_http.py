"""HTTP seam: files uploaded from the browser land in the import folder, whole, where the
watcher picks them up like any Incoming track."""

import errno

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.jobs import JobQueue
from bears.core.models import Base
from bears.modules.importer import router as importer_router_module
from bears.modules.importer import uploads as uploads_module
from bears.modules.importer import watcher as watcher_module
from bears.modules.importer.models import PendingImport
from bears.modules.importer.watcher import ImportWatcher

FLAC = b"fLaC" + b"\x00" * 2000


@pytest.fixture
async def client(tmp_path, monkeypatch):
    import_dir = tmp_path / "import"
    import_dir.mkdir()
    monkeypatch.setattr(importer_router_module.settings, "import_dir", import_dir)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(watcher_module, "async_session", maker)
    monkeypatch.setattr(jobs_module, "async_session", maker)
    monkeypatch.setattr(uploads_module, "uploads", uploads_module.Uploads())

    async def _session():
        async with maker() as s:
            yield s

    app = FastAPI()
    app.include_router(importer_router_module.router)
    app.dependency_overrides[get_session] = _session
    app.state.import_watcher = ImportWatcher(JobQueue())

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.import_dir = import_dir  # type: ignore[attr-defined]
        c.session_maker = maker  # type: ignore[attr-defined]
        c.watcher = app.state.import_watcher  # type: ignore[attr-defined]
        yield c
    await engine.dispose()


async def _upload(client, upload: str, path: str, content=FLAC) -> httpx.Response:
    return await client.put(
        f"/api/importer/uploads/{upload}", params={"path": path}, content=content
    )


def _visible_files(import_dir) -> list[str]:
    """Everything in the import folder outside its dot-directories, as the user sees it."""
    return sorted(
        str(p.relative_to(import_dir))
        for p in import_dir.rglob("*")
        if p.is_file() and not any(part.startswith(".") for part in p.relative_to(import_dir).parts)
    )


async def _incoming_paths(client) -> list[str]:
    async with client.session_maker() as s:
        return sorted((await s.execute(select(PendingImport.source_path))).scalars())


async def test_an_uploaded_flac_lands_in_the_import_folder_and_becomes_an_incoming_track(
    client,
) -> None:
    resp = await _upload(client, "u1", "Song.flac")

    assert resp.status_code == 201
    assert resp.json() == {"path": "Song.flac"}
    assert (client.import_dir / "Song.flac").read_bytes() == FLAC
    await client.watcher.poll_once()
    await client.watcher.poll_once()  # the second poll sees its size has settled
    assert await _incoming_paths(client) == [str(client.import_dir / "Song.flac")]


async def test_a_folder_upload_recreates_the_folder_and_a_second_one_lands_beside_it(
    client,
) -> None:
    files = [
        "Doolittle/01 Debaser.flac",
        "Doolittle/02 Tame.flac",
        "Doolittle/cover.jpg",
        "Doolittle/CD2/01 Wave of Mutilation.flac",
    ]
    for upload in ("first", "second"):
        for path in files:
            assert (await _upload(client, upload, path)).status_code == 201

    assert _visible_files(client.import_dir) == [
        "Doolittle (2)/01 Debaser.flac",
        "Doolittle (2)/02 Tame.flac",
        "Doolittle (2)/CD2/01 Wave of Mutilation.flac",
        "Doolittle (2)/cover.jpg",
        "Doolittle/01 Debaser.flac",
        "Doolittle/02 Tame.flac",
        "Doolittle/CD2/01 Wave of Mutilation.flac",
        "Doolittle/cover.jpg",
    ]


async def test_a_taken_file_name_gets_a_number(client) -> None:
    (client.import_dir / "Song.flac").write_bytes(b"already here")

    resp = await _upload(client, "u1", "Song.flac")

    assert resp.json() == {"path": "Song (2).flac"}
    assert (client.import_dir / "Song.flac").read_bytes() == b"already here"
    assert (client.import_dir / "Song (2).flac").read_bytes() == FLAC


@pytest.mark.parametrize(
    "path",
    ["booklet.pdf", "../escape.flac", "/etc/escape.flac", "Album/../../escape.flac", "cover.jpg"],
)
async def test_what_isnt_audio_or_leaves_the_upload_is_refused_and_nothing_is_written(
    client, path
) -> None:
    resp = await _upload(client, "u1", path)

    assert resp.status_code == 422
    assert resp.json()["detail"]
    assert list(client.import_dir.rglob("*")) == []
    assert not (client.import_dir.parent / "escape.flac").exists()


async def test_the_watcher_never_sees_a_partial_upload(client) -> None:
    seen_mid_upload: list[list[str]] = []

    async def body():
        yield FLAC[:1000]
        # Half the file is on the server: two polls would settle it, if it were visible.
        await client.watcher.poll_once()
        await client.watcher.poll_once()
        seen_mid_upload.append(_visible_files(client.import_dir))
        seen_mid_upload.append(await _incoming_paths(client))
        yield FLAC[1000:]

    resp = await _upload(client, "u1", "Song.flac", content=body())

    assert resp.status_code == 201
    assert seen_mid_upload == [[], []]
    assert (client.import_dir / "Song.flac").read_bytes() == FLAC


async def test_a_full_disk_says_so_and_leaves_no_partial_file(client, monkeypatch) -> None:
    real_open = open

    class FullDisk:
        def __init__(self, path, mode):
            self._file = real_open(path, mode)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._file.close()

        def write(self, chunk):
            self._file.write(chunk[:10])
            raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(uploads_module, "open", FullDisk, raising=False)

    resp = await _upload(client, "u1", "Album/Song.flac")

    assert resp.status_code == 507
    assert resp.json()["detail"] == "The server ran out of space"
    assert [p for p in client.import_dir.rglob("*") if p.is_file()] == []
