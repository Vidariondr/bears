"""HTTP seam: Accept records the final tags it wrote and the library path it moved the file to,
and Recently handled lists accepted Incoming tracks with those details."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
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


async def test_accept_records_the_year_and_track_it_kept_from_the_file(client, maker, incoming):
    write_tags(incoming, TrackTags(year=2008, track=7))
    without_year_or_track = {k: v for k, v in CANDIDATE.items() if k not in ("year", "track")}
    async with maker() as s:
        pending = await s.get(PendingImport, "p1")
        pending.candidates_json = json.dumps([without_year_or_track])
        await s.commit()

    response = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "c1"})

    assert response.status_code == 200
    body = response.json()
    written = read_tags(body["library_path"])
    assert (written.year, written.track) == (2008, 7)
    assert (body["final_tags"]["year"], body["final_tags"]["track"]) == (2008, 7)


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
