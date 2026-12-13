"""Existing album detection, driven through the importer's HTTP endpoints (seam 1): an Incoming
track's Candidates are flagged when the album folder the layout template would put them in
already exists in the library."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.core.settings_router import router as settings_router
from bears.modules.importer import matcher, service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router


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
async def client(maker, library_dir):
    app = FastAPI()
    app.include_router(importer_router)
    app.include_router(settings_router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


def _make_album(library_dir, *parts, tracks=("01 - Debaser.flac", "02 - Tame.flac")):
    album_dir = library_dir.joinpath(*parts)
    album_dir.mkdir(parents=True)
    for name in tracks:
        (album_dir / name).write_bytes(b"audio")
    (album_dir / "cover.jpg").write_bytes(b"not a track")
    return album_dir


DOOLITTLE = {
    "source": "itunes",
    "confidence": 0.6,
    "title": "Wave of Mutilation",
    "artist": "Pixies",
    "album": "Doolittle",
    "album_artist": "Pixies",
    "track": 3,
    "year": 1989,
}
SURFER_ROSA = {**DOOLITTLE, "source": "deezer", "confidence": 0.5, "album": "Surfer Rosa", "year": 1988}


async def _seed(maker, tmp_path, candidates):
    async with maker() as s:
        s.add(
            PendingImport(
                id="p1",
                source_path=str(tmp_path / "import" / "wave.flac"),
                status="needs_review",
                candidates_json=json.dumps(candidates),
            )
        )
        await s.commit()


async def test_default_template_flags_candidate_adding_to_existing_album(client, maker, tmp_path, library_dir):
    _make_album(library_dir, "Pixies", "Doolittle")
    await _seed(maker, tmp_path, [SURFER_ROSA, DOOLITTLE])

    response = await client.get("/api/importer/pending/p1")

    assert response.status_code == 200
    candidates = response.json()["candidates"]
    assert [c["album"] for c in candidates] == ["Surfer Rosa", "Doolittle"]
    assert candidates[0]["fits_existing_album"] is False
    assert candidates[0]["existing_album_track_count"] is None
    assert candidates[1]["fits_existing_album"] is True
    assert candidates[1]["existing_album_track_count"] == 2


async def test_custom_template_with_year_is_followed(client, maker, tmp_path, library_dir):
    # The old hard-coded album_artist/album check would look in Pixies/Doolittle and miss this.
    _make_album(library_dir, "Pixies", "1989 - Doolittle", tracks=("01 - Debaser.flac",))
    response = await client.put(
        "/api/settings/library.layout_template",
        json={"value": "{album_artist}/{year} - {album}/{track:02d} - {title}.{ext}"},
    )
    assert response.status_code == 200
    await _seed(maker, tmp_path, [DOOLITTLE, SURFER_ROSA])

    candidates = (await client.get("/api/importer/pending")).json()[0]["candidates"]

    assert [c["album"] for c in candidates] == ["Doolittle", "Surfer Rosa"]
    assert candidates[0]["fits_existing_album"] is True
    assert candidates[0]["existing_album_track_count"] == 1
    assert candidates[1]["fits_existing_album"] is False


async def test_sanitized_folder_names_match_like_accept(client, maker, tmp_path, library_dir):
    # accept sanitizes "/" in tag values to "_"; detection must look in the same folder.
    _make_album(library_dir, "AC_DC", "Back in Black")
    candidate = {**DOOLITTLE, "artist": "AC/DC", "album_artist": "AC/DC", "album": "Back in Black"}
    await _seed(maker, tmp_path, [candidate])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert candidates[0]["fits_existing_album"] is True


async def test_manually_searched_candidates_are_flagged_and_appended_in_order(
    client, maker, tmp_path, library_dir, monkeypatch
):
    _make_album(library_dir, "Pixies", "Doolittle")
    await _seed(maker, tmp_path, [SURFER_ROSA])

    async def _itunes(_query):
        return {
            "results": [
                {
                    "trackName": "Wave of Mutilation",
                    "artistName": "Pixies",
                    "collectionName": "Doolittle",
                    "trackNumber": 3,
                    "releaseDate": "1989-04-17T00:00:00Z",
                }
            ]
        }

    async def _empty_deezer(_query):
        return {"data": []}

    async def _empty_mb(*_args, **_kwargs):
        return {"recordings": []}

    monkeypatch.setattr(matcher.itunes_api, "search", _itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)
    monkeypatch.setattr(matcher.musicbrainz_api, "search_recordings", _empty_mb)

    response = await client.post("/api/importer/pending/p1/search", json={"query": "pixies wave"})

    assert response.status_code == 200
    candidates = response.json()["candidates"]
    assert [c["album"] for c in candidates] == ["Surfer Rosa", "Doolittle"]
    assert candidates[0]["fits_existing_album"] is False
    assert candidates[1]["fits_existing_album"] is True
    assert candidates[1]["existing_album_track_count"] == 2


async def test_candidate_without_album_never_reported_as_existing_album(client, maker, tmp_path, library_dir):
    _make_album(library_dir, "Unknown Artist", "Unknown Album")
    await _seed(maker, tmp_path, [{"source": "tags-only", "confidence": 0.1, "title": "Wave"}])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert candidates[0]["fits_existing_album"] is False


def _tagged_track(audio_file, album_dir, name, **tags):
    path = audio_file("flac", album_dir / name)
    write_tags(path, TrackTags(**tags))
    return path


async def test_existing_album_lists_its_tracks_with_filename_fallback(
    client, maker, tmp_path, library_dir, audio_file
):
    album_dir = library_dir / "Pixies" / "Doolittle"
    _tagged_track(audio_file, album_dir, "b.flac", title="Hey", track=5)
    _tagged_track(audio_file, album_dir, "a.flac", title="Debaser", track=1)
    _tagged_track(audio_file, album_dir, "07 - Untagged Song.flac")
    (album_dir / "cover.jpg").write_bytes(b"not a track")
    await _seed(maker, tmp_path, [SURFER_ROSA, DOOLITTLE])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert candidates[0]["existing_album_tracks"] is None
    assert candidates[1]["existing_album_tracks"] == [
        {"disc": None, "track": 1, "title": "Debaser", "filename": "a.flac"},
        {"disc": None, "track": 5, "title": "Hey", "filename": "b.flac"},
        {"disc": None, "track": 7, "title": "07 - Untagged Song", "filename": "07 - Untagged Song.flac"},
    ]


async def test_candidate_track_number_taken_in_existing_album_is_flagged(
    client, maker, tmp_path, library_dir, audio_file
):
    album_dir = library_dir / "Pixies" / "Doolittle"
    _tagged_track(audio_file, album_dir, "x.flac", title="Some Other Song", track=3)
    track_two = {**DOOLITTLE, "source": "deezer", "title": "Dead", "track": 2}
    no_number = {**DOOLITTLE, "source": "tags-only", "track": None}
    await _seed(maker, tmp_path, [DOOLITTLE, track_two, no_number, SURFER_ROSA])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert [c["track_number_taken"] for c in candidates] == [True, False, False, False]


async def test_track_number_on_another_disc_is_free(client, maker, tmp_path, library_dir, audio_file):
    album_dir = library_dir / "Pixies" / "Doolittle"
    _tagged_track(audio_file, album_dir, "x.flac", title="Some Other Song", track=3, disc=2)
    await _seed(maker, tmp_path, [{**DOOLITTLE, "disc": 1}, {**DOOLITTLE, "disc": 2}])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert [c["track_number_taken"] for c in candidates] == [False, True]
