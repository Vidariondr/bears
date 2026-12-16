"""HTTP seam: Accept gives a track the cover its Cover art mode promises (GLOSSARY.md).

Embedded mode keeps a file's Embedded cover, or embeds the selected Candidate's cover when it has
none, and never touches a Folder cover. File mode keeps the album's Folder cover, or writes one
from the Candidate's cover, else the Embedded cover, then clears the embedded pictures, but only
once the art is safe in the folder. A cover failure never blocks Accept. The UI can fetch an
Incoming track's current Embedded cover and its album's Folder cover."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.covers import CoverImage, read_front_cover, set_cover_fetcher, write_front_cover
from bears.core.db import get_session
from bears.core.models import Base
from bears.core.settings_store import set_setting
from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router
from bears.tests.core.picture_helpers import add_back_cover, back_covers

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
ALBUM = ("Pixies", "Doolittle")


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


# --- File mode -------------------------------------------------------------------------------

FOLDER = b"\xff\xd8\xff\xe0" + b"the album's folder cover" * 10
BACK = b"\x89PNG\r\n\x1a\n" + b"back cover" * 10


@pytest.fixture
async def file_mode(maker):
    async with maker() as s:
        await set_setting(s, "library.cover_art_mode", "file")


def _album_files(library_dir) -> set[str]:
    return {p.name for p in library_dir.joinpath(*ALBUM).iterdir()}


async def test_file_mode_keeps_an_existing_folder_cover_and_clears_the_embedded_one(
    client, incoming, library_dir, covers, file_mode
):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "Folder.JPG").write_bytes(FOLDER)
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)

    response = await _accept(client)

    assert response.status_code == 200
    assert response.json()["cover_warning"] is None
    assert _album_files(library_dir) == {"Folder.JPG", TARGET[-1]}
    assert (album / "Folder.JPG").read_bytes() == FOLDER
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) is None
    assert back_covers(track) == []
    _, requested = covers
    assert requested == []


async def test_file_mode_writes_the_candidates_cover_as_the_folder_cover(
    client, incoming, library_dir, covers, file_mode
):
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)

    response = await _accept(client, candidate_index=1)

    assert response.status_code == 200
    assert response.json()["cover_warning"] is None
    assert _album_files(library_dir) == {"cover.jpg", TARGET[-1]}
    assert library_dir.joinpath(*ALBUM, "cover.jpg").read_bytes() == FROM_DEEZER
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) is None
    assert back_covers(track) == []


async def test_file_mode_without_a_candidate_cover_moves_the_embedded_cover_to_the_folder(
    client, incoming, library_dir, covers, file_mode
):
    await incoming(embedded=EXISTING)

    response = await _accept(client, candidate_index=2)

    assert response.status_code == 200
    assert response.json()["cover_warning"] is None
    assert _album_files(library_dir) == {"cover.png", TARGET[-1]}
    assert library_dir.joinpath(*ALBUM, "cover.png").read_bytes() == EXISTING
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None


async def test_file_mode_falls_back_to_the_embedded_cover_when_the_download_fails(
    client, incoming, library_dir, covers, file_mode
):
    served, _ = covers
    served.clear()
    await incoming(embedded=EXISTING)

    response = await _accept(client)

    assert response.status_code == 200
    assert library_dir.joinpath(*ALBUM, "cover.png").read_bytes() == EXISTING
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert "The embedded cover became the folder cover" in response.json()["cover_warning"]


async def test_file_mode_with_no_art_anywhere_accepts_without_a_cover(
    client, incoming, library_dir, covers, file_mode
):
    await incoming()

    response = await _accept(client, candidate_index=2)

    assert response.status_code == 200
    assert response.json()["cover_warning"] is None
    assert _album_files(library_dir) == {TARGET[-1]}


async def test_file_mode_with_a_failed_download_and_no_embedded_cover_warns(
    client, incoming, library_dir, covers, file_mode
):
    served, _ = covers
    served.clear()
    await incoming()

    response = await _accept(client)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert _album_files(library_dir) == {TARGET[-1]}
    assert "Accepted without a cover" in response.json()["cover_warning"]


async def test_file_mode_never_clears_embedded_art_it_could_not_put_in_the_folder(
    client, incoming, library_dir, covers, file_mode
):
    # A directory squatting on cover.png: the Folder cover can't be written there.
    library_dir.joinpath(*ALBUM, "cover.png").mkdir(parents=True)
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)

    response = await _accept(client, candidate_index=2)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) == CoverImage.from_bytes(EXISTING)
    assert back_covers(track) == [BACK]
    assert "embedded cover was kept" in response.json()["cover_warning"]


async def test_embedded_mode_never_touches_a_folder_cover(client, incoming, library_dir, covers):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "cover.jpg").write_bytes(FOLDER)
    await incoming()

    response = await _accept(client)

    assert response.status_code == 200
    assert (album / "cover.jpg").read_bytes() == FOLDER
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(FROM_ITUNES)


# --- The album's current Folder cover --------------------------------------------------------


async def test_a_candidates_album_folder_cover_is_listed_and_served(
    client, incoming, library_dir, covers
):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "Front.jpg").write_bytes(FOLDER)
    (album / "01 - Debaser.mp3").write_bytes(b"audio")
    await incoming()

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/folder-cover?candidate_index=1")

    assert listed[0]["candidates"][1]["folder_cover"] == "Front.jpg"
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == FOLDER


async def test_a_new_album_or_one_without_a_cover_file_has_no_folder_cover(
    client, incoming, library_dir, covers
):
    await incoming()

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/folder-cover?candidate_index=0")

    assert listed[0]["candidates"][0]["folder_cover"] is None
    assert response.status_code == 404

    library_dir.joinpath(*ALBUM).mkdir(parents=True)
    listed = (await client.get("/api/importer/pending")).json()
    assert listed[0]["candidates"][0]["folder_cover"] is None
