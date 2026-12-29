"""HTTP seam: acting on an Incoming album. A file's track can be picked by hand; a member can be
taken out; Break up dissolves the album; Accept album puts every member into the library as one
background job (resumable: Try again carries on where a failure stopped it); Reject album
Rejects them all, with Undo. Every outbound call is answered by `http_wire`.

Scenario: Pixies' *Doolittle* dropped as a folder, its files identified by AcoustID →
MusicBrainz."""

import asyncio
import json
from datetime import UTC, datetime

import httpx
import mutagen
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.jobs import JobQueue
from bears.core.library import scan as library_scan
from bears.core.library.models import DownloadRequest
from bears.core.models import Base, Job
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.modules.importer import album_accept, album_cover, album_review, service
from bears.modules.importer import watcher as watcher_module
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.router import router as importer_router
from bears.tests.modules.importer.set_aside_area import set_aside_files

DOOLITTLE = "5b11f4ce-a62d-471e-81fc-a69a8278c7da"
TITLES = ["Debaser", "Tame", "Wave of Mutilation", "I Bleed"]


@pytest.fixture(autouse=True)
def _fresh_caches():
    album_review.forget_cached()
    yield
    album_review.forget_cached()


@pytest.fixture
def rescans(monkeypatch) -> list[int]:
    """Navidrome rescans asked for (none reach a real Navidrome)."""
    asked: list[int] = []

    async def _start_scan(self):
        asked.append(1)

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)
    return asked


@pytest.fixture
async def maker(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(library_scan, "async_session", maker)
    monkeypatch.setattr(jobs_module, "async_session", maker)
    monkeypatch.setattr(album_accept, "async_session", maker)
    monkeypatch.setattr(watcher_module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
def queue() -> JobQueue:
    queue = JobQueue()
    album_accept.register_accept_album_job(queue)
    return queue


@pytest.fixture
async def client(maker, queue, rescans, tmp_path, monkeypatch):
    import_dir = tmp_path / "import"
    import_dir.mkdir()
    library_dir = tmp_path / "library"
    library_dir.mkdir()
    monkeypatch.setattr(service.settings, "import_dir", import_dir)
    monkeypatch.setattr(service.settings, "library_dir", library_dir)
    app = FastAPI()
    app.include_router(importer_router)
    app.state.job_queue = queue

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.import_dir = import_dir  # type: ignore[attr-defined]
        c.library_dir = library_dir  # type: ignore[attr-defined]
        yield c


@pytest.fixture
def length(audio_file, tmp_path) -> float:
    return mutagen.File(audio_file("mp3", tmp_path / "probe.mp3")).info.length


def _candidate(n: int) -> dict:
    """A MusicBrainz Candidate naming track `n` (1-based) of *Doolittle*."""
    return {
        "id": f"c-{n}",
        "source": "acoustid+musicbrainz",
        "confidence": 0.95,
        "title": TITLES[n - 1],
        "artist": "Pixies",
        "artists": ["Pixies"],
        "album": "Doolittle",
        "album_artist": "Pixies",
        "album_artists": ["Pixies"],
        "track": n,
        "disc": 1,
        "year": 1989,
        "musicbrainz_trackid": f"rec-{n}",
        "musicbrainz_releasetrackid": f"{DOOLITTLE}-rt-{n}",
        "musicbrainz_albumid": DOOLITTLE,
    }


async def _album(client, maker, audio_file, tracks: list[int], extra: dict | None = None):
    """Incoming album `a1` in `Pixies/Doolittle/`: member `p<n>` is file `0<n> - <title>.mp3`,
    identified as track n. `extra` maps more file names to their Candidates."""
    folder = client.import_dir / "Pixies" / "Doolittle"
    files = {f"0{n} - {TITLES[n - 1]}.mp3": [_candidate(n)] for n in tracks}
    files.update(extra or {})
    async with maker() as s:
        s.add(IncomingAlbum(id="a1", folder=str(folder)))
        for i, (name, candidates) in enumerate(files.items()):
            path = audio_file("mp3", folder / name)
            write_tags(path, TrackTags(title="old title", album="old album"))
            s.add(
                PendingImport(
                    id=f"p{tracks[i] if i < len(tracks) else 90 + i}",
                    source_path=str(path),
                    status="needs_review",
                    candidates_json=json.dumps(candidates),
                    incoming_album_id="a1",
                )
            )
        await s.commit()
    return folder


def _release(length: float) -> dict:
    return {
        "id": DOOLITTLE,
        "title": "Doolittle",
        "date": "1989-04-17",
        "status": "Official",
        "artist-credit": [{"name": "Pixies", "joinphrase": ""}],
        "release-group": {"primary-type": "Album", "secondary-types": []},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"{DOOLITTLE}-rt-{n}",
                        "position": n,
                        "title": title,
                        "length": round(length * 1000),
                        "artist-credit": [{"name": "Pixies", "joinphrase": ""}],
                        "recording": {"id": f"rec-{n}", "isrcs": []},
                    }
                    for n, title in enumerate(TITLES, start=1)
                ],
            }
        ],
    }


def _services(length: float):
    def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "musicbrainz.org" and path.startswith("/ws/2/release/"):
            return httpx.Response(200, json=_release(length))
        if request.url.host == "musicbrainz.org":
            return httpx.Response(200, json={"releases": []})
        return httpx.Response(200, json={"data": [], "total": 0})

    return reply


def _placed(album: dict) -> dict[int, list[str]]:
    return {t["position"]: t["member_ids"] for t in album["tracks"]}


async def _drain(queue: JobQueue) -> None:
    while await queue._run_once():
        pass


async def _status(maker, member_id: str) -> str:
    async with maker() as s:
        return (await s.get(PendingImport, member_id)).status


# --- Placing by hand --------------------------------------------------------------------------


async def test_a_file_placed_by_hand_stays_there_until_another_release_is_chosen(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))

    moved = await client.put("/api/importer/albums/a1/placements/p2", json={"track": "1-4"})
    assert moved.status_code == 200, moved.text
    assert _placed(moved.json()) == {1: ["p1"], 2: [], 3: [], 4: ["p2"]}

    out = await client.put("/api/importer/albums/a1/placements/p1", json={"track": None})
    assert out.json()["not_on_release"] == ["p1"]
    reloaded = (await client.get("/api/importer/albums/a1")).json()
    assert _placed(reloaded) == {1: [], 2: [], 3: [], 4: ["p2"]}
    assert reloaded["not_on_release"] == ["p1"]

    chosen = next(c for c in reloaded["candidates"] if c["id"] == reloaded["chosen_id"])
    again = await client.put("/api/importer/albums/a1/release", json=chosen)
    assert _placed(again.json()) == {1: ["p1"], 2: ["p2"], 3: [], 4: []}


async def test_a_member_shows_what_is_in_the_file_and_what_it_will_be(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))

    album = (await client.get("/api/importer/albums/a1")).json()

    member = next(m for m in album["members"] if m["id"] == "p2")
    assert member["path"] == "Pixies/Doolittle/02 - Tame.mp3"
    assert member["format"] == "MP3"
    assert member["file_tags"]["title"] == "old title"
    assert member["will_be"] == {
        "title": "Tame",
        "artist": "Pixies",
        "album": "Doolittle",
        "track": 2,
    }


async def test_accept_album_waits_for_every_file_on_its_own_track(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))

    await client.put("/api/importer/albums/a1/placements/p2", json={"track": None})
    held = (await client.put("/api/importer/albums/a1/placements/p3", json={"track": "1-1"})).json()

    assert held["blockers"] == ["1 file not on a track", "1 track with two files"]
    refused = await client.post("/api/importer/albums/a1/accept", json={})
    assert refused.status_code == 409
    assert "1 file not on a track" in refused.json()["detail"]


# --- Take out, Break up -----------------------------------------------------------------------


async def test_a_member_taken_out_becomes_a_single_track_and_stays_one(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))

    resp = await client.post("/api/importer/albums/a1/members/p3/take-out")
    assert resp.status_code == 200, resp.text

    albums = (await client.get("/api/importer/albums")).json()
    assert albums == [{"id": "a1", "folder": "Pixies/Doolittle", "member_ids": ["p1", "p2"]}]
    # The watcher groups the folder again when a file arrives: the taken-out one stays out.
    await watcher_module.ImportWatcher(JobQueue())._group_by_folder(client.import_dir)
    albums = (await client.get("/api/importer/albums")).json()
    assert albums[0]["member_ids"] == ["p1", "p2"]


async def test_an_album_left_with_one_member_dissolves(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))

    await client.post("/api/importer/albums/a1/members/p2/take-out")

    assert (await client.get("/api/importer/albums")).json() == []
    async with maker() as s:
        assert (await s.get(PendingImport, "p1")).incoming_album_id is None


async def test_break_up_makes_every_member_single(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])

    resp = await client.post("/api/importer/albums/a1/break-up")

    assert resp.status_code == 200, resp.text
    assert (await client.get("/api/importer/albums")).json() == []
    await watcher_module.ImportWatcher(JobQueue())._group_by_folder(client.import_dir)
    assert (await client.get("/api/importer/albums")).json() == []


# --- Accept album -----------------------------------------------------------------------------


async def test_accept_album_puts_every_member_in_one_album_folder_with_the_releases_tags(
    client, maker, audio_file, http_wire, length, queue, rescans
) -> None:
    folder = await _album(client, maker, audio_file, [1, 2, 3])
    (folder / "cover.jpg").write_bytes(b"not really a jpeg")
    (folder / "rip.log").write_text("EAC")
    http_wire.respond(_services(length))

    started = await client.post("/api/importer/albums/a1/accept", json={})
    assert started.status_code == 200, started.text
    assert started.json()["accept"]["status"] == "running"
    await _drain(queue)

    for n in (1, 2, 3):
        async with maker() as s:
            row = await s.get(PendingImport, f"p{n}")
        assert row.status == "accepted"
        tags = read_tags(row.library_path)
        assert (tags.title, tags.album, tags.album_artist, tags.track, tags.year) == (
            TITLES[n - 1],
            "Doolittle",
            "Pixies",
            n,
            1989,
        )
        assert tags.musicbrainz_albumid == DOOLITTLE
        assert tags.musicbrainz_releasetrackid == f"{DOOLITTLE}-rt-{n}"
        assert (tags.disc, tags.disc_total, tags.album_comment) == (1, 1, None)
    async with maker() as s:
        paths = [(await s.get(PendingImport, f"p{n}")).library_path for n in (1, 2, 3)]
    assert len({str(p).rsplit("/", 1)[0] for p in paths}) == 1
    assert rescans == [1]
    # The panel follows the progress even once the album has left the list.
    assert (await client.get("/api/importer/albums/a1")).status_code == 404
    progress = (await client.get("/api/importer/albums/a1/accept")).json()
    assert (progress["status"], progress["done"], progress["total"]) == ("done", 3, 3)
    # The dropped folder held no more audio: it went, cover and log with it.
    assert not folder.exists()
    assert (client.import_dir / "Pixies").exists() is False or not any(
        (client.import_dir / "Pixies").iterdir()
    )


async def test_accept_album_writes_the_releases_comment_and_disc_total(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    # Track 3 on a second medium of a Release with a comment (library-backlog 04).
    await _album(client, maker, audio_file, [1, 2])
    release = _release(length)
    first, second = release["media"][0]["tracks"][:2], release["media"][0]["tracks"][2:]
    release["media"] = [{"position": 1, "tracks": first}, {"position": 2, "tracks": second}]
    release["disambiguation"] = "2014 remaster"

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == f"/ws/2/release/{DOOLITTLE}":
            return httpx.Response(200, json=release)
        return _services(length)(request)

    http_wire.respond(reply)
    started = await client.post("/api/importer/albums/a1/accept", json={})
    assert started.status_code == 200, started.text
    await _drain(queue)

    for n in (1, 2):
        async with maker() as s:
            tags = read_tags((await s.get(PendingImport, f"p{n}")).library_path)
        assert (tags.disc, tags.disc_total, tags.album_comment) == (1, 2, "2014 remaster")


async def test_the_dropped_folder_stays_while_it_still_holds_audio(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    folder = await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))
    await client.post("/api/importer/albums/a1/members/p3/take-out")

    await client.post("/api/importer/albums/a1/accept", json={})
    await _drain(queue)

    assert await _status(maker, "p1") == "accepted"
    assert (folder / "03 - Wave of Mutilation.mp3").is_file()


async def test_a_failure_part_way_keeps_the_rest_in_the_album_and_try_again_resumes(
    client, maker, audio_file, http_wire, length, queue, monkeypatch, rescans
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))
    real_move = service.atomic_move
    moves = []

    def failing_move(src, dst):
        moves.append(src)
        if len(moves) == 2:
            raise OSError(28, "No space left on device")
        return real_move(src, dst)

    monkeypatch.setattr(service, "atomic_move", failing_move)

    await client.post("/api/importer/albums/a1/accept", json={})
    await _drain(queue)

    assert [await _status(maker, f"p{n}") for n in (1, 2, 3)] == [
        "accepted",
        "needs_review",
        "needs_review",
    ]
    album = (await client.get("/api/importer/albums/a1")).json()
    assert [m["id"] for m in album["members"]] == ["p2", "p3"]
    assert album["accept"]["status"] == "failed"
    assert "02 - Tame.mp3" in album["accept"]["error"]
    handled = (await client.get("/api/importer/albums/handled")).json()
    assert [(h["action"], h["album"], h["tracks"], h["total"]) for h in handled] == [
        ("accepted", "Doolittle", 1, 3)
    ]
    assert rescans == [1]  # what did go in shows in Navidrome

    retried = await client.post("/api/importer/albums/a1/accept", json={})
    assert retried.status_code == 200, retried.text
    await _drain(queue)

    assert [await _status(maker, f"p{n}") for n in (1, 2, 3)] == ["accepted"] * 3
    handled = (await client.get("/api/importer/albums/handled")).json()
    assert [(h["tracks"], h["total"]) for h in handled] == [(3, 3)]
    assert sorted(handled[0]["member_ids"]) == ["p1", "p2", "p3"]


async def test_an_accept_run_again_after_a_restart_redoes_no_file(
    client, maker, audio_file, http_wire, length, queue, monkeypatch
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    real_move = service.atomic_move
    moves = []

    def counted_move(src, dst):
        moves.append(src)
        return real_move(src, dst)

    monkeypatch.setattr(service, "atomic_move", counted_move)
    await client.post("/api/importer/albums/a1/accept", json={})
    await _drain(queue)
    assert len(moves) == 2

    # A job a stop interrupted runs again from the start (`bears.core.jobs`).
    await album_accept.run_accept_album({"album_id": "a1"})

    assert len(moves) == 2
    assert [await _status(maker, f"p{n}") for n in (1, 2)] == ["accepted", "accepted"]


# --- The library check (Navidrome PID rule) ---------------------------------------------------


async def test_files_whose_library_path_holds_a_track_need_replace_anyway(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    check = (await client.post("/api/importer/albums/a1/library-check")).json()
    assert [r["exists"] for r in check["rows"]] == [False, False]
    # Put a library track where the first file would go.
    target = client.library_dir / check["rows"][0]["target_path"]
    audio_file("mp3", target)
    write_tags(target, TrackTags(title="Debaser", album="Doolittle", album_artist="Pixies"))

    check = (await client.post("/api/importer/albums/a1/library-check")).json()
    taken = check["rows"][0]
    assert (taken["member_id"], taken["exists"]) == ("p1", True)
    assert taken["replace_verdict"]
    assert taken["pid_reason"].startswith("track PID:")
    refused = await client.post("/api/importer/albums/a1/accept", json={})
    assert refused.status_code == 409
    assert await _status(maker, "p1") == "needs_review"

    old = target.read_bytes()
    forced = await client.post("/api/importer/albums/a1/accept", json={"force": True})
    assert forced.status_code == 200, forced.text
    await _drain(queue)
    assert [await _status(maker, f"p{n}") for n in (1, 2)] == ["accepted", "accepted"]
    # The library track it replaced is kept in the set-aside area (importer-backlog 53).
    assert set_aside_files() == {target.name: old}


# --- Reject album -----------------------------------------------------------------------------


async def test_reject_album_rejects_every_member_and_undo_brings_the_album_back(
    client, maker, audio_file, http_wire, length
) -> None:
    folder = await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))

    resp = await client.post("/api/importer/albums/a1/reject")
    assert resp.status_code == 200, resp.text
    assert [await _status(maker, f"p{n}") for n in (1, 2, 3)] == ["rejected"] * 3
    assert (await client.get("/api/importer/albums")).json() == []
    handled = (await client.get("/api/importer/albums/handled")).json()
    assert [(h["action"], h["album"], h["tracks"]) for h in handled] == [
        ("rejected", "Doolittle", 3)
    ]

    undone = await client.post("/api/importer/albums/a1/undo-reject")
    assert undone.status_code == 200, undone.text
    assert [await _status(maker, f"p{n}") for n in (1, 2, 3)] == ["needs_review"] * 3
    assert (folder / "01 - Debaser.mp3").is_file()
    albums = (await client.get("/api/importer/albums")).json()
    assert albums[0]["member_ids"] == ["p1", "p2", "p3"]
    assert (await client.get("/api/importer/albums/handled")).json() == []


# --- Grouping by hand -------------------------------------------------------------------------


async def _singles(client, maker, audio_file, tracks: list[int], requested: int | None = None):
    """Single Incoming tracks `s<n>` loose in the import folder, each identified as track n of
    *Doolittle*; `requested` names one that answers a Redownload (a Replacement Candidate)."""
    async with maker() as s:
        if requested is not None:
            now = datetime.now(UTC)
            s.add(
                DownloadRequest(id=1, track_id=7, status="arrived", created_at=now, updated_at=now)
            )
        for n in tracks:
            path = audio_file("mp3", client.import_dir / f"{TITLES[n - 1]}.mp3")
            s.add(
                PendingImport(
                    id=f"s{n}",
                    source_path=str(path),
                    status="needs_review",
                    candidates_json=json.dumps([_candidate(n)]),
                    download_request_id=1 if n == requested else None,
                )
            )
        await s.commit()


async def test_single_tracks_grouped_by_hand_make_an_incoming_album_with_no_folder(
    client, maker, audio_file, http_wire, length
) -> None:
    await _singles(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))

    resp = await client.post("/api/importer/albums", json={"member_ids": ["s2", "s1"]})

    assert resp.status_code == 200, resp.text
    album_id = resp.json()["id"]
    assert resp.json() == {"id": album_id, "folder": None, "member_ids": ["s1", "s2"]}
    assert (await client.get("/api/importer/albums")).json() == [resp.json()]
    pending = {p["id"]: p for p in (await client.get("/api/importer/pending")).json()}
    assert pending["s1"]["incoming_album_id"] == album_id
    assert pending["s3"]["incoming_album_id"] is None
    detail = (await client.get(f"/api/importer/albums/{album_id}")).json()
    assert detail["folder"] is None
    assert _placed(detail) == {1: ["s1"], 2: ["s2"], 3: [], 4: []}
    # The watcher's folder grouping leaves it alone.
    await watcher_module.ImportWatcher(JobQueue())._group_by_folder(client.import_dir)
    assert (await client.get("/api/importer/albums")).json() == [resp.json()]


async def test_grouping_by_hand_needs_two_single_tracks(client, maker, audio_file) -> None:
    await _album(client, maker, audio_file, [1, 2])
    await _singles(client, maker, audio_file, [3])

    one = await client.post("/api/importer/albums", json={"member_ids": ["s3"]})
    assert one.status_code == 409
    in_an_album = await client.post("/api/importer/albums", json={"member_ids": ["s3", "p1"]})
    assert in_an_album.status_code == 409
    gone = await client.post("/api/importer/albums", json={"member_ids": ["s3", "nope"]})
    assert gone.status_code == 404
    assert [a["id"] for a in (await client.get("/api/importer/albums")).json()] == ["a1"]


async def test_a_requested_file_cant_be_grouped_by_hand(client, maker, audio_file) -> None:
    await _singles(client, maker, audio_file, [1, 2], requested=2)

    pending = {p["id"]: p for p in (await client.get("/api/importer/pending")).json()}
    assert (pending["s1"]["requested"], pending["s2"]["requested"]) == (False, True)
    refused = await client.post("/api/importer/albums", json={"member_ids": ["s1", "s2"]})

    assert refused.status_code == 409
    assert "already knows where it goes" in refused.json()["detail"]
    assert (await client.get("/api/importer/albums")).json() == []


async def test_an_album_grouped_by_hand_is_accepted_like_a_folders(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    await _singles(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    grouped = await client.post("/api/importer/albums", json={"member_ids": ["s1", "s2"]})
    album_id = grouped.json()["id"]

    started = await client.post(f"/api/importer/albums/{album_id}/accept", json={})
    assert started.status_code == 200, started.text
    await _drain(queue)

    assert [await _status(maker, f"s{n}") for n in (1, 2)] == ["accepted", "accepted"]
    async with maker() as s:
        row = await s.get(PendingImport, "s2")
    tags = read_tags(row.library_path)
    assert (tags.title, tags.album, tags.track) == ("Tame", "Doolittle", 2)
    assert client.import_dir.is_dir()  # no folder to delete: the import folder stays
    handled = (await client.get("/api/importer/albums/handled")).json()
    assert [(h["action"], h["album"], h["tracks"]) for h in handled] == [
        ("accepted", "Doolittle", 2)
    ]


# --- While Accept album runs, and when it can't finish ----------------------------------------


async def test_a_failure_outside_a_file_ends_the_accept_as_failed_with_try_again(
    client, maker, audio_file, http_wire, length, queue, monkeypatch
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    real_image_for = album_cover.image_for

    async def broken_cover(*args):
        raise RuntimeError("the cover store is gone")

    monkeypatch.setattr(album_cover, "image_for", broken_cover)
    await client.post("/api/importer/albums/a1/accept", json={})
    await _drain(queue)

    progress = (await client.get("/api/importer/albums/a1/accept")).json()
    assert progress["status"] == "failed"
    assert progress["error"]
    monkeypatch.setattr(album_cover, "image_for", real_image_for)
    retried = await client.post("/api/importer/albums/a1/accept", json={})
    assert retried.status_code == 200, retried.text
    await _drain(queue)
    assert [await _status(maker, f"p{n}") for n in (1, 2)] == ["accepted"] * 2


async def test_while_accept_album_runs_nothing_else_changes_the_album(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))
    album = (await client.get("/api/importer/albums/a1")).json()
    chosen = next(c for c in album["candidates"] if c["id"] == album["chosen_id"])
    started = await client.post("/api/importer/albums/a1/accept", json={})
    assert started.status_code == 200, started.text

    api = "/api/importer/albums/a1"
    refused = [
        await client.put(f"{api}/placements/p2", json={"track": "1-4"}),
        await client.post(f"{api}/members/p3/take-out"),
        await client.post(f"{api}/break-up"),
        await client.put(f"{api}/tag-edits", json={"album": {"album": "Mine"}, "tracks": {}}),
        await client.post(f"{api}/tag-by-hand"),
        await client.put(f"{api}/tag-by-hand", json={"album": {}, "rows": []}),
        await client.put(f"{api}/chosen-cover", json={"kind": "url", "url": "http://x/c.jpg"}),
        await client.put(f"{api}/chosen-cover/upload", files={"file": ("c.png", b"x")}),
        await client.delete(f"{api}/chosen-cover"),
        await client.post(f"{api}/reject"),
        await client.put(f"{api}/release", json=chosen),
    ]

    assert [r.status_code for r in refused] == [409] * len(refused)
    assert all("Accept album" in r.json()["detail"] for r in refused)
    await _drain(queue)
    assert [await _status(maker, f"p{n}") for n in (1, 2, 3)] == ["accepted"] * 3


async def test_the_accept_job_keeps_what_changed_in_the_album_meanwhile(
    client, maker, audio_file, http_wire, length, queue, monkeypatch
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    real_register = service._register_in_library
    calls = []

    async def register(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            async with maker() as s:
                album = await s.get(IncomingAlbum, "a1")
                album.set_state(noted="meanwhile")
                await s.commit()
        return await real_register(*args, **kwargs)

    monkeypatch.setattr(service, "_register_in_library", register)
    await client.post("/api/importer/albums/a1/accept", json={})
    await _drain(queue)

    async with maker() as s:
        state = (await s.get(IncomingAlbum, "a1")).state
    assert state["noted"] == "meanwhile"
    assert state["accept"]["status"] == "done"


async def test_two_quick_accepts_queue_one_job(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))

    answers = await asyncio.gather(
        client.post("/api/importer/albums/a1/accept", json={}),
        client.post("/api/importer/albums/a1/accept", json={}),
    )

    assert sorted(a.status_code for a in answers) == [200, 409]
    async with maker() as s:
        jobs = (await s.execute(select(Job).where(Job.type == album_accept.ACCEPT_JOB))).all()
    assert len(jobs) == 1


async def test_the_dropped_folder_stays_while_it_holds_anything_but_companion_files(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    folder = await _album(client, maker, audio_file, [1, 2])
    (folder / "cover.jpg").write_bytes(b"jpeg")
    (folder / "album.cue").write_text("cue")
    (folder / "03 - Wave of Mutilation.flac.part").write_bytes(b"half a download")
    http_wire.respond(_services(length))

    await client.post("/api/importer/albums/a1/accept", json={})
    await _drain(queue)

    assert await _status(maker, "p1") == "accepted"
    assert (folder / "03 - Wave of Mutilation.flac.part").is_file()
    assert (folder / "cover.jpg").is_file()


def _deezer_services(length: float):
    tracks = [{"id": 900 + n, "title": t, "track_position": n, "disk_number": 1,
               "duration": max(1, round(length)), "isrc": None, "artist": {"name": "Pixies"}}
              for n, t in enumerate(TITLES, start=1)]  # fmt: skip
    album = {"id": 302127, "title": "Doolittle", "artist": {"name": "Pixies"},
             "release_date": "1989-04-17", "record_type": "album"}  # fmt: skip

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/album/302127":
            return httpx.Response(200, json=album)
        if request.url.path == "/album/302127/tracks":
            return httpx.Response(200, json={"data": tracks, "total": len(tracks)})
        if request.url.host == "musicbrainz.org":
            return httpx.Response(200, json={"releases": []})
        return httpx.Response(200, json={"data": [], "total": 0})

    return reply


async def test_accept_album_onto_a_deezer_release_writes_no_musicbrainz_release_ids(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    def deezer(n: int) -> dict:
        return {"id": f"dz-{n}", "source": "deezer", "confidence": 0.9, "title": TITLES[n - 1],
                "artist": "Pixies", "album": "Doolittle", "album_artist": "Pixies",
                "track": n, "disc": 1, "deezer_album_id": "302127"}  # fmt: skip

    folder = await _album(client, maker, audio_file, [], {f"0{n}.mp3": [deezer(n)] for n in (1, 2)})
    for n in (1, 2):
        write_tags(
            folder / f"0{n}.mp3",
            TrackTags(
                title=TITLES[n - 1],
                track=n,
                musicbrainz_albumid="someone-elses-album",
                musicbrainz_releasetrackid="someone-elses-track",
            ),
        )
    http_wire.respond(_deezer_services(length))
    album = (await client.get("/api/importer/albums/a1")).json()
    assert album["chosen_id"] == "deezer:302127"

    started = await client.post("/api/importer/albums/a1/accept", json={})
    assert started.status_code == 200, started.text
    await _drain(queue)

    async with maker() as s:
        rows = [await s.get(PendingImport, f"p{90 + i}") for i in (0, 1)]
    for row in rows:
        assert row.status == "accepted"
        tags = read_tags(row.library_path)
        assert (tags.musicbrainz_albumid, tags.musicbrainz_releasetrackid) == (None, None)


OTHER = "0aaaaaaa-0000-0000-0000-000000000088"


async def test_try_again_carries_on_onto_the_release_the_first_accept_used(
    client, maker, audio_file, http_wire, length, queue, monkeypatch
) -> None:
    # p3 names an earlier pressing: once p1 is in, the two left would rank it first.
    other = {**_candidate(3), "id": "c-3b", "musicbrainz_albumid": OTHER, "year": 1988,
             "musicbrainz_releasetrackid": f"{OTHER}-rt-3"}  # fmt: skip
    await _album(client, maker, audio_file, [1, 2, 3])
    async with maker() as s:
        row = await s.get(PendingImport, "p3")
        row.candidates_json = json.dumps([other])
        await s.commit()

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "musicbrainz.org" and request.url.path.endswith(OTHER):
            release = _release(length)
            tracks = release["media"][0]["tracks"]
            for t in tracks:
                t["id"] = t["id"].replace(DOOLITTLE, OTHER)
            return httpx.Response(200, json={**release, "id": OTHER, "date": "1988"})
        return _services(length)(request)

    http_wire.respond(reply)
    album = (await client.get("/api/importer/albums/a1")).json()
    assert album["chosen_id"] == f"musicbrainz:{DOOLITTLE}"
    real_move = service.atomic_move
    moves = []

    def failing_move(src, dst):
        moves.append(src)
        if len(moves) == 2:
            raise OSError(28, "No space left on device")
        return real_move(src, dst)

    monkeypatch.setattr(service, "atomic_move", failing_move)
    await client.post("/api/importer/albums/a1/accept", json={})
    await _drain(queue)
    assert await _status(maker, "p1") == "accepted"

    retried = await client.post("/api/importer/albums/a1/accept", json={})
    assert retried.status_code == 200, retried.text
    await _drain(queue)

    async with maker() as s:
        rows = [await s.get(PendingImport, f"p{n}") for n in (1, 2, 3)]
    assert [r.status for r in rows] == ["accepted"] * 3
    assert {read_tags(r.library_path).musicbrainz_albumid for r in rows} == {DOOLITTLE}
    assert len({str(r.library_path).rsplit("/", 1)[0] for r in rows}) == 1


async def test_an_accept_checks_again_that_each_target_is_still_free(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    check = (await client.post("/api/importer/albums/a1/library-check")).json()
    await client.post("/api/importer/albums/a1/accept", json={})
    # Before the job gets to it, a library track lands where the second file would go.
    taken = client.library_dir / check["rows"][1]["target_path"]
    audio_file("mp3", taken)
    write_tags(taken, TrackTags(title="Tame", album="Doolittle", album_artist="Pixies"))
    before = taken.read_bytes()

    await _drain(queue)

    assert [await _status(maker, f"p{n}") for n in (1, 2)] == ["accepted", "needs_review"]
    assert taken.read_bytes() == before
    progress = (await client.get("/api/importer/albums/a1/accept")).json()
    assert progress["status"] == "failed"
    assert "02 - Tame.mp3" in progress["error"]


async def test_an_accept_interrupted_before_its_rescan_still_asks_for_one(
    client, maker, audio_file, http_wire, length, monkeypatch, rescans
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    real_register = service._register_in_library
    calls = []

    async def stopped_after_the_last(*args, **kwargs):
        await real_register(*args, **kwargs)
        calls.append(1)
        if len(calls) == 2:
            raise asyncio.CancelledError  # Bears stopped here

    monkeypatch.setattr(service, "_register_in_library", stopped_after_the_last)
    await client.post("/api/importer/albums/a1/accept", json={})
    with pytest.raises(asyncio.CancelledError):
        await album_accept.run_accept_album({"album_id": "a1"})
    assert rescans == []

    await album_accept.run_accept_album({"album_id": "a1"})  # the job runs again

    assert rescans == [1]
    progress = (await client.get("/api/importer/albums/a1/accept")).json()
    assert (progress["status"], progress["done"]) == ("done", 2)
