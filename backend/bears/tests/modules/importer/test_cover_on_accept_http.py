"""HTTP seam: Accept in embedded Cover art mode keeps a file's Embedded cover, or embeds the
selected Candidate's cover when it has none; a cover failure never blocks Accept. The UI can
fetch an Incoming track's current Embedded cover."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.covers import CoverImage, read_front_cover, set_cover_fetcher, write_front_cover
from bears.core.db import get_session
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router

EXISTING = b"\x89PNG\r\n\x1a\n" + b"the file's own cover" * 10
FROM_ITUNES = b"\xff\xd8\xff\xe0" + b"itunes cover" * 10
FROM_DEEZER = b"\xff\xd8\xff\xe0" + b"deezer cover" * 10

CANDIDATES = [
    {
        "source": "itunes",
        "confidence": 0.8,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
        "cover_url": "https://covers.test/itunes.jpg",
    },
    {
        "source": "deezer",
        "confidence": 0.7,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
        "cover_url": "https://covers.test/deezer.jpg",
    },
    {
        "source": "tags-only",
        "confidence": 0.1,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
    },
]
TARGET = ("Pixies", "Doolittle", "03 - Wave of Mutilation.mp3")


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


async def _accept(client, candidate_index=0):
    return await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_index": candidate_index}
    )


async def test_accept_keeps_an_existing_embedded_cover(client, incoming, library_dir, covers):
    await incoming(embedded=EXISTING)

    response = await _accept(client)

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(EXISTING)
    assert response.json()["cover_warning"] is None
    _, requested = covers
    assert requested == []


async def test_accept_embeds_the_selected_candidates_cover_when_there_is_none(
    client, incoming, library_dir, covers
):
    await incoming()

    response = await _accept(client, candidate_index=1)

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(FROM_DEEZER)
    assert response.json()["cover_warning"] is None


async def test_accept_without_any_cover_to_use_leaves_the_file_without_one(
    client, incoming, library_dir, covers
):
    await incoming()

    response = await _accept(client, candidate_index=2)

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert response.json()["cover_warning"] is None


async def test_a_failed_cover_download_still_accepts_with_a_warning(
    client, incoming, library_dir, covers
):
    served, _ = covers
    served.clear()
    await incoming()

    response = await _accept(client)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert library_dir.joinpath(*TARGET).is_file()
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert "cover" in response.json()["cover_warning"]


async def test_a_cover_that_is_not_jpeg_or_png_still_accepts_with_a_warning(
    client, incoming, library_dir, covers
):
    served, _ = covers
    served["https://covers.test/itunes.jpg"] = b"<html>not an image</html>"
    await incoming()

    response = await _accept(client)

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert "JPEG or PNG" in response.json()["cover_warning"]


async def test_an_incoming_tracks_embedded_cover_can_be_fetched(client, incoming, covers):
    await incoming(embedded=EXISTING)

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/cover")

    assert listed[0]["has_embedded_cover"] is True
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == EXISTING


async def test_an_incoming_track_without_an_embedded_cover_says_so(client, incoming, covers):
    await incoming()

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/cover")

    assert listed[0]["has_embedded_cover"] is False
    assert response.status_code == 404
