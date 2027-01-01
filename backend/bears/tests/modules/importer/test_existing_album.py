"""Existing album detection, driven through the importer's HTTP endpoints (seam 1): an Incoming
track's Candidates are flagged when the Library already has an album with the album key the
Candidate would get (its MusicBrainz Album Id, else album artist + album), wherever its folder."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core.db import get_session, make_engine
from bears.core.library import register_file
from bears.core.library import scan as library_scan
from bears.core.models import Base
from bears.core.settings_router import router as settings_router
from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router
from bears.modules.importer.schemas import TrackCandidate
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource


@pytest.fixture
async def maker(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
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


@pytest.fixture
async def client(maker, library_dir):
    app = FastAPI()
    app.include_router(importer_router)
    app.include_router(settings_router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest.fixture
def library_track(library_dir, audio_file, maker):
    """Put a tagged audio file at `relative` in the music folder and record it in the Library
    (as Accept or a Library scan would)."""

    async def _make(relative: str, **tags):
        path = audio_file("flac", library_dir / relative)
        write_tags(path, TrackTags(**tags))
        assert await register_file(path) is not None
        return path

    return _make


PIXIES = {"artist": "Pixies", "album_artist": "Pixies", "album": "Doolittle"}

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
SURFER_ROSA = {
    **DOOLITTLE,
    "source": "deezer",
    "confidence": 0.5,
    "album": "Surfer Rosa",
    "year": 1988,
}


async def _doolittle(library_track, folder="Pixies/Doolittle"):
    await library_track(f"{folder}/01 - Debaser.flac", **PIXIES, title="Debaser", track=1)
    await library_track(f"{folder}/02 - Tame.flac", **PIXIES, title="Tame", track=2)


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


async def test_candidate_adding_to_a_library_album_is_flagged(
    client, maker, tmp_path, library_track
):
    await _doolittle(library_track)
    await _seed(maker, tmp_path, [SURFER_ROSA, DOOLITTLE])

    response = await client.get("/api/importer/pending/p1")

    assert response.status_code == 200
    candidates = response.json()["candidates"]
    assert [c["album"] for c in candidates] == ["Surfer Rosa", "Doolittle"]
    assert candidates[0]["fits_existing_album"] is False
    assert candidates[0]["existing_album_track_count"] is None
    assert candidates[1]["fits_existing_album"] is True
    assert candidates[1]["existing_album_track_count"] == 2


async def test_an_existing_album_carries_the_release_comment_it_shows(
    client, maker, tmp_path, library_track
):
    # Two editions without an album id: the Candidate with the comment joins the one with it.
    await _doolittle(library_track)
    await library_track(
        "Pixies/Doolittle (streaming)/01 - Debaser.flac",
        **PIXIES, title="Debaser", track=1, album_comment="Streaming release",
    )  # fmt: skip
    await _seed(maker, tmp_path, [DOOLITTLE, {**DOOLITTLE, "album_comment": "Streaming release"}])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert [(c["existing_album_track_count"], c["existing_album_comment"]) for c in candidates] == [
        (2, None),
        (1, "Streaming release"),
    ]


async def test_album_in_a_folder_the_layout_template_would_not_give_is_found(
    client, maker, tmp_path, library_track
):
    await _doolittle(library_track, folder="old rips/pixies - doolittle (1989)")
    await _seed(maker, tmp_path, [DOOLITTLE, SURFER_ROSA])

    candidates = (await client.get("/api/importer/pending")).json()[0]["candidates"]

    assert candidates[0]["fits_existing_album"] is True
    assert candidates[0]["existing_album_track_count"] == 2
    assert candidates[1]["fits_existing_album"] is False


async def test_a_template_folder_the_library_does_not_know_is_not_an_existing_album(
    client, maker, tmp_path, library_dir
):
    album = library_dir / "Pixies" / "Doolittle"
    album.mkdir(parents=True)
    (album / "01 - Debaser.flac").write_bytes(b"not in the Library yet")
    await _seed(maker, tmp_path, [DOOLITTLE])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert candidates[0]["fits_existing_album"] is False


async def test_album_artist_and_album_match_regardless_of_case_and_spacing(
    client, maker, tmp_path, library_track
):
    await library_track(
        "AC_DC/Back in Black/01.flac", album_artist="ac/dc", album="Back  in black", title="Hells"
    )
    candidate = {**DOOLITTLE, "artist": "AC/DC", "album_artist": "AC/DC", "album": "Back in Black"}
    await _seed(maker, tmp_path, [candidate])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert candidates[0]["fits_existing_album"] is True


async def test_musicbrainz_album_id_decides_the_album(client, maker, tmp_path, library_track):
    await library_track(
        "Pixies/Doolittle/01.flac", **PIXIES, title="Debaser", musicbrainz_albumid="AAAA-1989"
    )
    same_release = {
        **DOOLITTLE,
        "musicbrainz_albumid": "aaaa-1989",
        "album": "Doolittle (Remaster)",
    }
    other_release = {**DOOLITTLE, "source": "musicbrainz", "musicbrainz_albumid": "bbbb-2014"}
    no_release = {**DOOLITTLE, "source": "deezer"}
    await _seed(maker, tmp_path, [same_release, other_release, no_release])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert [c["fits_existing_album"] for c in candidates] == [True, False, False]


async def test_a_release_candidate_does_not_join_an_album_without_a_release_id(
    client, maker, tmp_path, library_track
):
    # Importer-backlog issue 29: the library album has no MusicBrainz Album Id, so a Candidate
    # carrying one would become a second Navidrome album, even in the same folder.
    nin = {"artist": "Nine Inch Nails", "album_artist": "Nine Inch Nails", "album": "The Slip"}
    await library_track("Nine Inch Nails/The Slip/01 - 999,999.flac", **nin, title="999,999")
    slip = {**DOOLITTLE, **nin, "title": "Lights in the Sky", "track": 4}
    await _seed(
        maker,
        tmp_path,
        [
            {**slip, "source": "acoustid+musicbrainz", "musicbrainz_albumid": "12b57d46"},
            {**slip, "source": "acoustid+musicbrainz", "musicbrainz_albumid": "d3252f73"},
            {**slip, "source": "deezer"},
        ],
    )

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert [c["fits_existing_album"] for c in candidates] == [False, False, True]


async def test_manually_searched_candidates_are_flagged_and_appended_in_order(
    client, maker, tmp_path, library_track, candidate_sources
):
    await _doolittle(library_track)
    await _seed(maker, tmp_path, [SURFER_ROSA])
    hit = TrackCandidate(
        source="itunes",
        confidence=0.5,
        title="Wave of Mutilation",
        artist="Pixies",
        album="Doolittle",
        album_artist="Pixies",
        track=3,
        year=1989,
    )
    candidate_sources(
        manual_search=[FakeCandidateSource(search_results=[hit]), FakeCandidateSource()]
    )

    response = await client.post("/api/importer/pending/p1/search", json={"query": "pixies wave"})

    assert response.status_code == 200
    candidates = response.json()["candidates"]
    assert [c["album"] for c in candidates] == ["Surfer Rosa", "Doolittle"]
    assert candidates[0]["fits_existing_album"] is False
    assert candidates[1]["fits_existing_album"] is True
    assert candidates[1]["existing_album_track_count"] == 2


async def test_candidate_without_album_never_reported_as_existing_album(
    client, maker, tmp_path, library_track
):
    # Untagged library files share the empty album key; a bare Candidate must not join them.
    await library_track("Unknown Artist/Unknown Album/x.flac")
    await _seed(maker, tmp_path, [{"source": "tags-only", "confidence": 0.1, "title": "Wave"}])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert candidates[0]["fits_existing_album"] is False


async def test_existing_album_lists_its_library_tracks_with_filename_fallback(
    client, maker, tmp_path, library_track
):
    await library_track("Pixies/Doolittle/b.flac", **PIXIES, title="Hey", track=5)
    await library_track("Pixies/Doolittle/a.flac", **PIXIES, title="Debaser", track=1)
    await library_track("Pixies/Doolittle/07 - Untitled Song.flac", **PIXIES)
    # A track of the same album in another folder (a Scattered album) is listed too.
    await library_track("Pixies/Bonus/c.flac", **PIXIES, title="Gouge", track=2, disc=2)
    await _seed(maker, tmp_path, [SURFER_ROSA, DOOLITTLE])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert candidates[0]["existing_album_tracks"] is None
    assert candidates[1]["existing_album_track_count"] == 4
    assert candidates[1]["existing_album_tracks"] == [
        {"disc": None, "track": 1, "title": "Debaser", "filename": "a.flac"},
        {"disc": None, "track": 5, "title": "Hey", "filename": "b.flac"},
        {
            "disc": None,
            "track": 7,
            "title": "07 - Untitled Song",
            "filename": "07 - Untitled Song.flac",
        },
        {"disc": 2, "track": 2, "title": "Gouge", "filename": "c.flac"},
    ]


async def test_candidate_track_number_taken_by_a_library_track_is_flagged(
    client, maker, tmp_path, library_track
):
    await library_track("elsewhere/x.flac", **PIXIES, title="Some Other Song", track=3)
    track_two = {**DOOLITTLE, "source": "deezer", "title": "Dead", "track": 2}
    no_number = {**DOOLITTLE, "source": "tags-only", "track": None}
    await _seed(maker, tmp_path, [DOOLITTLE, track_two, no_number, SURFER_ROSA])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert [c["track_number_taken"] for c in candidates] == [True, False, False, False]


async def test_track_number_on_another_disc_is_free(client, maker, tmp_path, library_track):
    await library_track("Pixies/Doolittle/x.flac", **PIXIES, title="Other", track=3, disc=2)
    # A second disc, so a disc 1 Candidate keeps its disc (a one-disc album's is taken over).
    await library_track("Pixies/Doolittle/y.flac", **PIXIES, title="First", track=1, disc=1)
    await _seed(maker, tmp_path, [{**DOOLITTLE, "disc": 1}, {**DOOLITTLE, "disc": 2}])

    candidates = (await client.get("/api/importer/pending/p1")).json()["candidates"]

    assert [c["track_number_taken"] for c in candidates] == [False, True]
