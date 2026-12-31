"""HTTP seam: after a Library scan, the tracklists of albums linked by their tags are fetched in
the background ("Getting tracklists"), so their Missing counts, the Missing filter and Library
Candidates work without opening each album. MusicBrainz is faked on `http_wire`."""

import json

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core import jobs as jobs_module
from bears.core.db import get_session, make_engine
from bears.core.library import scan as scan_module
from bears.core.library import tracklists as tracklists_module
from bears.core.models import Base, Job
from bears.core.tags import TrackTags, write_tags
from bears.main import app, job_queue
from bears.modules.importer import service as importer_service
from bears.modules.importer.models import PendingImport

TWENTY_ONE = "1a2b3c4d-0000-4000-8000-000000000021"
NINETEEN = "1a2b3c4d-0000-4000-8000-000000000019"
GONE = "1a2b3c4d-0000-4000-8000-000000000404"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, scan_module, tracklists_module):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
async def client(session_maker, tmp_path, monkeypatch):
    root = tmp_path / "music"
    root.mkdir()
    (tmp_path / "import").mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(importer_service.settings, "import_dir", tmp_path / "import")

    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def album(tmp_path, audio_file):
    """Files 1 and 2 of an album tagged with its MusicBrainz Album Id."""

    def _make(name: str, mbid: str) -> None:
        for n in (1, 2):
            path = audio_file("mp3", dest=tmp_path / "music" / "Adele" / name / f"{n:02}.mp3")
            write_tags(
                path,
                TrackTags(
                    title=f"{name} song {n}",
                    track=n,
                    album=name,
                    album_artist="Adele",
                    artist="Adele",
                    musicbrainz_albumid=mbid,
                    musicbrainz_releasetrackid=f"{mbid}-t{n}",
                ),
            )

    return _make


def _release(mbid: str, name: str, tracks: int) -> dict:
    return {
        "id": mbid,
        "title": name,
        "status": "Official",
        "release-group": {"primary-type": "Album"},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"{mbid}-t{n}",
                        "position": n,
                        "title": f"{name} song {n}",
                        "length": 1000,
                        "artist-credit": [{"name": "Adele", "joinphrase": ""}],
                        "recording": {"id": f"{mbid}-rec-{n}"},
                    }
                    for n in range(1, tracks + 1)
                ],
            }
        ],
    }


def musicbrainz(releases: dict[str, httpx.Response | dict]):
    def reply(request: httpx.Request) -> httpx.Response:
        mbid = request.url.path.removeprefix("/ws/2/release/")
        found = releases[mbid]
        return found if isinstance(found, httpx.Response) else httpx.Response(200, json=found)

    return reply


async def _scan_and_drain(client) -> None:
    started = await client.post("/api/library/scan", json={"full": False})
    assert started.status_code == 200, started.text
    while await job_queue._run_once():
        pass


async def _albums(client, *filters: str) -> dict[str, dict]:
    page = (await client.get("/api/library/albums", params={"filter": list(filters)})).json()
    return {a["album"]: a for a in page["albums"]}


def _looked_up(http_wire) -> list[str]:
    return [r.url.path.removeprefix("/ws/2/release/") for r in http_wire.requests]


async def test_after_a_scan_a_tags_linked_album_shows_its_missing_tracks_unopened(
    client, album, http_wire
):
    album("21", TWENTY_ONE)
    http_wire.respond(musicbrainz({TWENTY_ONE: _release(TWENTY_ONE, "21", 11)}))

    await _scan_and_drain(client)

    twenty_one = (await _albums(client))["21"]
    assert (twenty_one["release_track_count"], twenty_one["missing_count"]) == (11, 9)
    assert list(await _albums(client, "missing")) == ["21"]
    assert _looked_up(http_wire) == [TWENTY_ONE]

    # Cached now: the next scan doesn't fetch it again.
    await _scan_and_drain(client)
    assert _looked_up(http_wire) == [TWENTY_ONE]


async def test_the_rows_the_page_shows_come_back_alone_with_their_counts(client, album, http_wire):
    # The page refreshes the rows it shows while Getting tracklists runs, not its whole list.
    album("21", TWENTY_ONE)
    album("19", NINETEEN)
    http_wire.respond(
        musicbrainz(
            {TWENTY_ONE: _release(TWENTY_ONE, "21", 11), NINETEEN: _release(NINETEEN, "19", 12)}
        )
    )
    await _scan_and_drain(client)
    listed = await _albums(client)

    rows = await client.get(
        "/api/library/albums/rows", params={"id": [listed["21"]["id"], 999_999]}
    )

    assert rows.status_code == 200, rows.text
    assert rows.json() == [listed["21"]]  # the same row as the list's; a gone album is left out
    assert (rows.json()[0]["release_track_count"], rows.json()[0]["missing_count"]) == (11, 9)


async def test_an_incoming_missing_track_then_gets_a_library_candidate(
    client, album, http_wire, session_maker, tmp_path, audio_file
):
    album("21", TWENTY_ONE)
    http_wire.respond(musicbrainz({TWENTY_ONE: _release(TWENTY_ONE, "21", 11)}))
    await _scan_and_drain(client)

    path = audio_file("flac", tmp_path / "import" / "11.flac")
    write_tags(path, TrackTags(title="21 song 11", artist="Adele"))
    candidate = {
        "id": "single",
        "source": "musicbrainz",
        "confidence": 0.9,
        "title": "21 song 11",
        "artist": "Adele",
        "album": "Some single",
        "album_artist": "Adele",
        "track": 1,
        "disc": 1,
        "musicbrainz_trackid": f"{TWENTY_ONE}-rec-11",
        "musicbrainz_albumid": "0a1b2c3d-0000-4000-8000-000000000001",
    }
    async with session_maker() as s:
        s.add(
            PendingImport(
                id="p1",
                source_path=str(path),
                status="needs_review",
                candidates_json=json.dumps([candidate]),
            )
        )
        await s.commit()

    response = await client.get("/api/importer/pending/p1")

    assert response.status_code == 200, response.text
    first = response.json()["candidates"][0]
    assert (first["source"], first["album"], first["track"]) == ("library", "21", 11)
    assert first["library_fit"]["kind"] == "fills"


async def test_a_failing_release_is_skipped_and_tried_again_after_the_next_scan(
    client, album, http_wire
):
    album("21", TWENTY_ONE)
    album("19", NINETEEN)
    album("Gone", GONE)
    releases = {
        TWENTY_ONE: httpx.Response(503),
        NINETEEN: _release(NINETEEN, "19", 12),
        GONE: httpx.Response(404, json={"error": "Not Found"}),
    }
    http_wire.respond(musicbrainz(releases))

    await _scan_and_drain(client)

    albums = await _albums(client)
    assert albums["19"]["missing_count"] == 10
    assert albums["21"]["missing_count"] is None
    assert albums["Gone"]["missing_count"] is None
    assert sorted(_looked_up(http_wire)) == sorted([TWENTY_ONE, NINETEEN, GONE])

    # MusicBrainz is back: 21 is tried again; the Release it doesn't know isn't.
    releases[TWENTY_ONE] = _release(TWENTY_ONE, "21", 11)
    http_wire.requests.clear()
    await _scan_and_drain(client)

    assert _looked_up(http_wire) == [TWENTY_ONE]
    assert (await _albums(client))["21"]["missing_count"] == 9


async def test_a_scan_finishing_while_the_job_waits_doesnt_queue_a_second(
    client, album, http_wire, session_maker
):
    album("21", TWENTY_ONE)
    http_wire.respond(musicbrainz({TWENTY_ONE: _release(TWENTY_ONE, "21", 11)}))

    await client.post("/api/library/scan", json={"full": False})
    assert await job_queue._run_once(scan_module.SCAN_JOB)
    state = (await client.get("/api/library/scan")).json()
    assert state["tracklists"] is not None  # queued: "Getting tracklists"
    await client.post("/api/library/scan", json={"full": True})
    assert await job_queue._run_once(scan_module.SCAN_JOB)
    while await job_queue._run_once():
        pass

    async with session_maker() as s:
        jobs = await s.scalar(
            select(func.count()).select_from(Job).where(Job.type == tracklists_module.JOB)
        )
    assert jobs == 1
    assert _looked_up(http_wire) == [TWENTY_ONE]
    assert (await client.get("/api/library/scan")).json()["tracklists"] is None
