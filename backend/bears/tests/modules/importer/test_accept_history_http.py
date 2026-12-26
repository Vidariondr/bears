"""HTTP seam: Accept records the final tags it wrote and the library path it moved the file to,
and Recently handled lists accepted Incoming tracks with those details."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.library import register_file
from bears.core.library import scan as library_scan
from bears.core.models import Base
from bears.core.settings_store import set_setting
from bears.core.tags import TrackTags, read_tags, write_tags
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
    "year": 1989,
}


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


@pytest.fixture(autouse=True)
def _no_navidrome(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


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
async def incoming(maker, tmp_path, audio_file):
    source = audio_file("mp3", tmp_path / "import" / "track.mp3")
    write_tags(source, TrackTags(title="Old Title"))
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
    return source


async def _accept_with_edit(client):
    return await client.post(
        "/api/importer/pending/p1/accept",
        json={"candidate_id": "c1", "tags_override": {"title": "Wave of Mutilation (UK Surf)"}},
    )


async def test_accept_records_the_edited_tags_and_the_library_path(client, incoming, library_dir):
    response = await _accept_with_edit(client)

    assert response.status_code == 200
    body = response.json()
    expected_path = library_dir / "Pixies" / "Doolittle" / "03 - Wave of Mutilation (UK Surf).mp3"
    assert body["library_path"] == str(expected_path)
    assert expected_path.is_file()
    assert body["final_tags"]["title"] == "Wave of Mutilation (UK Surf)"
    assert body["final_tags"]["album"] == "Doolittle"
    assert body["final_tags"]["year"] == 1989
    assert read_tags(expected_path).title == "Wave of Mutilation (UK Surf)"
    assert body["handled_at"] is not None


async def test_accept_writes_a_disc_number_set_by_hand(client, incoming):
    response = await client.post(
        "/api/importer/pending/p1/accept",
        json={"candidate_id": "c1", "tags_override": {"disc": 2}},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["final_tags"]["disc"] == 2
    assert read_tags(body["library_path"]).disc == 2


async def _offer(maker, candidate):
    async with maker() as s:
        pending = await s.get(PendingImport, "p1")
        pending.candidates_json = json.dumps([candidate])
        await s.commit()


async def _preview(client):
    response = await client.post("/api/importer/pending/p1/library-target", json={})
    assert response.status_code == 200
    return response.json()["target_path"]


async def test_accept_places_the_file_by_the_year_and_track_it_kept_from_the_file(
    client, maker, incoming, library_dir
):
    # Issue 38: a value Accept keeps from the file reaches the file name, not only the tags.
    write_tags(incoming, TrackTags(year=2008, track=7))
    await _offer(maker, {k: v for k, v in CANDIDATE.items() if k not in ("year", "track")})
    expected_path = library_dir / "Pixies" / "Doolittle" / "07 - Wave of Mutilation.mp3"

    previewed = await _preview(client)
    response = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "c1"})

    assert previewed == str(expected_path)
    assert response.status_code == 200
    body = response.json()
    assert body["library_path"] == str(expected_path)
    written = read_tags(expected_path)
    assert (written.year, written.track) == (2008, 7)
    assert (body["final_tags"]["year"], body["final_tags"]["track"]) == (2008, 7)


async def test_a_candidates_own_track_number_wins_over_the_files(client, incoming, library_dir):
    write_tags(incoming, TrackTags(track=7))
    expected_path = library_dir / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"

    previewed = await _preview(client)
    response = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "c1"})

    assert previewed == str(expected_path)
    assert response.json()["library_path"] == str(expected_path)
    assert read_tags(expected_path).track == 3


async def test_a_kept_disc_number_joins_its_disc_folder_of_an_existing_album(
    client, maker, incoming, library_dir, audio_file, monkeypatch
):
    # The Library's Doolittle has a folder per disc; the Candidate names no disc, the file says 2.
    monkeypatch.setattr(library_scan, "async_session", maker)
    album = library_dir / "Pixies" / "Doolittle"
    for disc, name in ((1, "Debaser"), (2, "Tame")):
        path = audio_file("mp3", album / f"CD{disc}" / f"01 - {name}.mp3")
        tags = TrackTags(title=name, artist="Pixies", album="Doolittle", album_artist="Pixies")
        write_tags(path, replace(tags, track=1, disc=disc))
        await register_file(path)
    write_tags(incoming, TrackTags(disc=2))
    expected_path = album / "CD2" / "03 - Wave of Mutilation.mp3"

    previewed = await _preview(client)
    response = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "c1"})

    assert previewed == str(expected_path)
    assert response.json()["library_path"] == str(expected_path)
    assert read_tags(expected_path).disc == 2


async def test_a_kept_track_number_already_in_the_existing_album_is_taken(
    client, maker, incoming, library_dir, audio_file, monkeypatch
):
    monkeypatch.setattr(library_scan, "async_session", maker)
    there = audio_file("mp3", library_dir / "Pixies" / "Doolittle" / "07 - Monkey Gone.mp3")
    write_tags(there, TrackTags(title="Monkey Gone", artist="Pixies", album="Doolittle", track=7))
    await register_file(there)
    write_tags(incoming, TrackTags(track=7))
    await _offer(maker, {k: v for k, v in CANDIDATE.items() if k != "track"})

    listed = (await client.get("/api/importer/pending")).json()

    assert listed[0]["candidates"][0]["track_number_taken"] is True


async def test_accept_records_the_path_rendered_from_a_custom_layout_template(
    client, maker, incoming, library_dir
):
    async with maker() as s:
        await set_setting(s, "library.layout_template", "{artist}/{year} - {album}/{title}.{ext}")
        await s.commit()

    body = (await _accept_with_edit(client)).json()

    expected_path = library_dir / "Pixies" / "1989 - Doolittle" / "Wave of Mutilation (UK Surf).mp3"
    assert body["library_path"] == str(expected_path)
    assert expected_path.is_file()


async def test_recently_handled_lists_accepted_tracks_with_their_details(client, incoming):
    await _accept_with_edit(client)

    handled = (await client.get("/api/importer/handled")).json()

    assert [(t["id"], t["status"]) for t in handled] == [("p1", "accepted")]
    assert handled[0]["final_tags"]["title"] == "Wave of Mutilation (UK Surf)"
    assert handled[0]["library_path"].endswith("03 - Wave of Mutilation (UK Surf).mp3")


async def test_recently_handled_includes_older_accepted_rows_without_details_newest_first(
    client, maker, incoming
):
    now = datetime.now(UTC)
    async with maker() as s:
        # Accepted before Accept recorded anything: no handled_at, final tags or library path.
        s.add(
            PendingImport(
                id="legacy",
                source_path="/import/legacy.mp3",
                status="accepted",
                updated_at=now - timedelta(days=2),
            )
        )
        s.add(
            PendingImport(
                id="ancient",
                source_path="/import/ancient.mp3",
                status="accepted",
                updated_at=now - timedelta(days=9),
            )
        )
        s.add(
            PendingImport(
                id="rej",
                source_path="/import/rej.mp3",
                status="rejected",
                handled_at=now - timedelta(days=1),
            )
        )
        await s.commit()
    await _accept_with_edit(client)

    handled = (await client.get("/api/importer/handled")).json()

    assert [t["id"] for t in handled] == ["p1", "rej", "legacy"]
    legacy = handled[2]
    assert legacy["final_tags"] is None
    assert legacy["library_path"] is None
