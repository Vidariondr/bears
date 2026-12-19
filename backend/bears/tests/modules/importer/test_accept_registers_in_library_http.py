"""HTTP seam: Accept puts its track in the Library tables at once (the importer calls
`bears.core.library.register_file`), so the Library doesn't wait for the next scan; a Replace
updates the existing track row, keeping its id. A failure to register never fails Accept."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import bears.core.library.models  # noqa: F401  (registers the Library tables on Base)
from bears.core.db import get_session
from bears.core.library import LibraryAlbum, LibraryTrack, scan_library
from bears.core.library import scan as library_scan
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router

CANDIDATE = {
    "id": "c1",
    "source": "itunes",
    "confidence": 0.8,
    "title": "Wave of Mutilation",
    "artist": "Pixies",
    "album": "Doolittle",
    "album_artist": "Pixies",
    "track": 3,
}
BODY = {"candidate_id": "c1"}


@pytest.fixture
async def maker(tmp_path, monkeypatch):
    # One file DB shared by the importer's session and the Library's own sessions.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(library_scan, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
def library_dir(tmp_path, monkeypatch):
    library = tmp_path / "library"
    library.mkdir()
    monkeypatch.setattr(service.settings, "library_dir", library)
    return library


@pytest.fixture(autouse=True)
def _no_navidrome(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


@pytest.fixture
async def client(maker, library_dir, tmp_path, monkeypatch):
    import_dir = tmp_path / "import"
    import_dir.mkdir()
    monkeypatch.setattr(service.settings, "import_dir", import_dir)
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
def incoming(maker, tmp_path, audio_file):
    async def _seed():
        source = audio_file("mp3", dest=tmp_path / "import" / "track.mp3")
        async with maker() as s:
            s.add(
                PendingImport(
                    id="p1",
                    source_path=str(source),
                    status="needs_review",
                    candidates_json=json.dumps([CANDIDATE]),
                )
            )
            await s.commit()

    return _seed


async def _tracks(maker) -> dict[str, LibraryTrack]:
    async with maker() as s:
        return {row.path: row for row in (await s.execute(select(LibraryTrack))).scalars()}


async def _albums(maker) -> list[LibraryAlbum]:
    async with maker() as s:
        return list((await s.execute(select(LibraryAlbum))).scalars())


async def test_accepted_track_is_in_the_library_at_once(client, maker, incoming, library_dir):
    await incoming()

    response = await client.post("/api/importer/pending/p1/accept", json=BODY)

    assert response.status_code == 200
    path = library_dir / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    tracks = await _tracks(maker)
    assert list(tracks) == [str(path)]
    assert tracks[str(path)].title == "Wave of Mutilation"
    [album] = await _albums(maker)
    assert (album.album, album.album_artist, album.track_count) == ("Doolittle", "Pixies", 1)
    assert album.key == tracks[str(path)].album_key

    summary = await scan_library()

    assert (summary.added, summary.changed, summary.removed) == (0, 0, 0)


async def test_replace_keeps_the_track_id(client, maker, incoming, library_dir, audio_file):
    existing = library_dir / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    audio_file("mp3", dest=existing)
    write_tags(existing, TrackTags(title="Wave (old rip)", album="Doolittle", artist="Pixies"))
    await scan_library()
    old_id = (await _tracks(maker))[str(existing)].id
    await incoming()

    response = await client.post("/api/importer/pending/p1/accept", json={**BODY, "force": True})

    assert response.status_code == 200
    row = (await _tracks(maker))[str(existing)]
    assert row.id == old_id
    assert row.title == "Wave of Mutilation"
    assert (await scan_library()).changed == 0


async def test_a_failed_registration_still_accepts(client, maker, incoming, monkeypatch):
    async def _broken(path, moved_from=None):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(service, "register_file", _broken)
    await incoming()

    response = await client.post("/api/importer/pending/p1/accept", json=BODY)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
