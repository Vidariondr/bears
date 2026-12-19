"""Download requests from the Library over HTTP: Redownload (track modal), Find download and Find
all missing (an album's Missing tracks), the request's state on its row, Retry after a failure,
and the request cancelled when its Missing track is filled another way. A fake `download.request`
handler stands in for the downloader, which isn't built."""

import json

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.jobs import JobQueue
from bears.core.library import download_requests, register_file
from bears.core.library import scan as scan_module
from bears.core.models import Base, Job
from bears.core.tags import TrackTags, write_tags
from bears.main import app

MBID = "0e8e6a4b-1b70-4c3e-8a5f-2d6c7f0b1a11"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, scan_module, download_requests):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await engine.dispose()


class FakeDownloader:
    """The `download.request` handler: remembers each payload; fails while `failing`."""

    def __init__(self) -> None:
        self.payloads: list[dict] = []
        self.failing = False

    async def __call__(self, payload: dict) -> None:
        self.payloads.append(payload)
        if self.failing:
            raise RuntimeError("nothing found on Soulseek")


@pytest.fixture
def queue(monkeypatch):
    """A fresh job queue on the app, watched for failed download jobs, with no handler yet."""
    fresh = JobQueue()
    monkeypatch.setattr(download_requests, "_queue", None)
    download_requests.register_download_requests(fresh)
    # Not monkeypatch: Starlette's State keeps its attributes in a dict monkeypatch can't restore.
    before = app.state.job_queue
    app.state.job_queue = fresh
    yield fresh
    app.state.job_queue = before


@pytest.fixture
def downloader(queue):
    fake = FakeDownloader()
    queue.register(download_requests.DOWNLOAD_JOB, fake)
    return fake


@pytest.fixture
async def client(session_maker, queue, tmp_path, monkeypatch):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)

    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def track(tmp_path, audio_file):
    def _make(relpath: str, **tags):
        path = audio_file("mp3", dest=tmp_path / "music" / relpath)
        write_tags(path, TrackTags(**tags))
        return path

    return _make


async def _jobs(session_maker) -> list[dict]:
    async with session_maker() as session:
        jobs = await session.scalars(select(Job).where(Job.type == "download.request"))
        return [{"status": j.status, **json.loads(j.payload)} for j in jobs]


async def _only_album(client) -> dict:
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    return (await client.get(f"/api/library/albums/{album['id']}")).json()


# --- Redownload -------------------------------------------------------------------------------


async def test_redownload_requests_the_track_and_shows_on_its_row(
    client, downloader, track, session_maker
):
    track("pixies/01.mp3", title="Debaser", artist="Pixies", album="Doolittle",
          album_artist="Pixies")  # fmt: skip
    await scan_module.scan_library()
    album = await _only_album(client)
    (row,) = album["tracks"]
    detail = (await client.get(f"/api/library/tracks/{row['id']}")).json()
    assert detail["actions"] == ["redownload"]

    response = await client.post(f"/api/library/tracks/{row['id']}/redownload")

    assert response.status_code == 200, response.text
    request = response.json()
    assert request["status"] == "requested"
    (job,) = await _jobs(session_maker)
    assert job == {
        "status": "queued",
        "artist": "Pixies",
        "title": "Debaser",
        "album": "Doolittle",
        "duration": pytest.approx(row["length"]),
        "request_id": request["id"],
    }
    (row,) = (await _only_album(client))["tracks"]
    assert row["download"] == {"id": request["id"], "status": "requested", "error": None}


async def test_with_no_handler_the_actions_are_absent(client, queue, track):
    track("pixies/01.mp3", title="Debaser", album="Doolittle", album_artist="Pixies")
    await scan_module.scan_library()
    album = await _only_album(client)
    track_id = album["tracks"][0]["id"]

    detail = (await client.get(f"/api/library/tracks/{track_id}")).json()
    refused = await client.post(f"/api/library/tracks/{track_id}/redownload")

    assert album["actions"] == []
    assert detail["actions"] == []
    assert refused.status_code == 409


async def test_with_the_downloader_module_off_the_actions_are_absent(
    client, downloader, track, monkeypatch
):
    monkeypatch.setattr(scan_module.settings, "module_downloader_enabled", False)
    track("pixies/01.mp3", title="Debaser", album="Doolittle", album_artist="Pixies")
    await scan_module.scan_library()

    album = await _only_album(client)

    assert album["actions"] == []


async def test_a_failed_job_shows_download_failed_and_retry_makes_a_new_request(
    client, downloader, queue, track, session_maker
):
    track("pixies/01.mp3", title="Debaser", album="Doolittle", album_artist="Pixies")
    await scan_module.scan_library()
    track_id = (await _only_album(client))["tracks"][0]["id"]
    downloader.failing = True
    first = (await client.post(f"/api/library/tracks/{track_id}/redownload")).json()

    await queue._run_once()

    (row,) = (await _only_album(client))["tracks"]
    assert row["download"] == {
        "id": first["id"],
        "status": "failed",
        "error": "nothing found on Soulseek",
    }
    retry = (await client.post(f"/api/library/tracks/{track_id}/redownload")).json()
    assert retry["id"] != first["id"]
    (row,) = (await _only_album(client))["tracks"]
    assert row["download"]["status"] == "requested"
    assert len(await _jobs(session_maker)) == 2


async def test_redownload_twice_keeps_the_one_request(client, downloader, track, session_maker):
    track("pixies/01.mp3", title="Debaser", album="Doolittle", album_artist="Pixies")
    await scan_module.scan_library()
    track_id = (await _only_album(client))["tracks"][0]["id"]

    first = (await client.post(f"/api/library/tracks/{track_id}/redownload")).json()
    again = (await client.post(f"/api/library/tracks/{track_id}/redownload")).json()

    assert first == again
    assert len(await _jobs(session_maker)) == 1


async def test_arrived_then_closed_the_track_shows_nothing(client, downloader, track):
    track("pixies/01.mp3", title="Debaser", album="Doolittle", album_artist="Pixies")
    await scan_module.scan_library()
    track_id = (await _only_album(client))["tracks"][0]["id"]
    request = (await client.post(f"/api/library/tracks/{track_id}/redownload")).json()

    assert await download_requests.record_arrival(request["id"], "/import/Debaser.flac")
    arrived = (await _only_album(client))["tracks"][0]["download"]
    found = await download_requests.request_for_import_path("/import/Debaser.flac")
    await download_requests.close_request(request["id"])

    assert arrived["status"] == "arrived"
    assert found is not None and found.id == request["id"]
    assert (await _only_album(client))["tracks"][0]["download"] is None


async def test_a_library_track_removed_by_a_scan_cancels_its_request(
    client, downloader, track, session_maker
):
    path = track("pixies/01.mp3", title="Debaser", album="Doolittle", album_artist="Pixies")
    track("pixies/02.mp3", title="Tame", album="Doolittle", album_artist="Pixies")
    await scan_module.scan_library()
    track_id = next(
        t["id"] for t in (await _only_album(client))["tracks"] if t["title"] == "Debaser"
    )
    request = (await client.post(f"/api/library/tracks/{track_id}/redownload")).json()

    path.unlink()
    await scan_module.scan_library()

    assert await download_requests.is_cancelled(request["id"])
    assert not await download_requests.record_arrival(request["id"], "/import/Debaser.flac")
    (job,) = await _jobs(session_maker)
    assert job["status"] == "cancelled"


# --- Find download / Find all missing ---------------------------------------------------------


def _release() -> dict:
    """A MusicBrainz release lookup reply: four 1-second tracks; track 3 is by a guest."""
    return {
        "id": MBID,
        "title": "Four",
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"rt-{n}",
                        "position": n,
                        "title": f"Song {n}",
                        "length": 1000,
                        "artist-credit": [
                            {"name": "Guest" if n == 3 else "Band", "joinphrase": ""}
                        ],
                        "recording": {"id": f"rec-{n}"},
                    }
                    for n in range(1, 5)
                ],
            }
        ],
    }


def _album_track(track, n: int):
    return track(f"band/{n:02}.mp3", title=f"Song {n}", track=n, album="Four",
                 album_artist="Band", musicbrainz_albumid=MBID)  # fmt: skip


@pytest.fixture
async def gappy_album(client, track, http_wire):
    """Album "Four" with tracks 1 and 4 only, its Release cached: tracks 2 and 3 are missing.
    Returns the album id."""
    for n in (1, 4):
        _album_track(track, n)
    await scan_module.scan_library()
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    http_wire.respond(_release())
    assert (await client.get(f"/api/library/albums/{album['id']}/release")).status_code == 200
    return album["id"]


async def _missing_rows(client, album_id: int) -> dict[str, dict]:
    release = (await client.get(f"/api/library/albums/{album_id}/release")).json()
    return {t["release_track_id"]: t for t in release["tracks"] if t["track_id"] is None}


async def test_find_download_requests_a_missing_track_with_its_tracklist_artist(
    client, downloader, gappy_album, session_maker
):
    response = await client.post(
        f"/api/library/albums/{gappy_album}/missing/download",
        json={"release_track_ids": ["rt-3"]},
    )

    assert response.status_code == 200, response.text
    (request,) = response.json()
    (job,) = await _jobs(session_maker)
    assert job == {
        "status": "queued",
        "artist": "Guest",
        "title": "Song 3",
        "album": "Four",
        "duration": 1.0,
        "request_id": request["id"],
    }
    rows = await _missing_rows(client, gappy_album)
    assert rows["rt-3"]["download"] == {"id": request["id"], "status": "requested", "error": None}
    assert rows["rt-2"]["download"] is None


async def test_find_all_missing_makes_one_request_per_missing_track(
    client, downloader, gappy_album, session_maker
):
    response = await client.post(f"/api/library/albums/{gappy_album}/missing/download")

    assert response.status_code == 200, response.text
    assert len(response.json()) == 2
    jobs = await _jobs(session_maker)
    assert sorted(j["title"] for j in jobs) == ["Song 2", "Song 3"]
    assert {j["artist"] for j in jobs} == {"Band", "Guest"}


async def test_a_track_that_isnt_missing_cant_be_requested(client, downloader, gappy_album):
    response = await client.post(
        f"/api/library/albums/{gappy_album}/missing/download",
        json={"release_track_ids": ["rt-1"]},
    )

    assert response.status_code == 409


async def test_filling_the_missing_track_another_way_cancels_its_request(
    client, downloader, gappy_album, track, session_maker
):
    (request,) = (
        await client.post(
            f"/api/library/albums/{gappy_album}/missing/download",
            json={"release_track_ids": ["rt-2"]},
        )
    ).json()

    await register_file(_album_track(track, 2))  # e.g. another Accept fills it

    assert await download_requests.is_cancelled(request["id"])
    (job,) = await _jobs(session_maker)
    assert job["status"] == "cancelled"
    rows = await _missing_rows(client, gappy_album)
    assert set(rows) == {"rt-3"}


async def test_after_a_close_the_missing_track_offers_find_download_again(
    client, downloader, gappy_album
):
    (request,) = (
        await client.post(
            f"/api/library/albums/{gappy_album}/missing/download",
            json={"release_track_ids": ["rt-2"]},
        )
    ).json()
    await download_requests.record_arrival(request["id"], "/import/Song 2.mp3")
    await download_requests.close_request(request["id"])  # the user Rejected it

    rows = await _missing_rows(client, gappy_album)

    assert rows["rt-2"]["download"] is None
