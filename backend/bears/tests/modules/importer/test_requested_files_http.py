"""HTTP seam: files that answer a Download request (Library ticket 31). The request's arrival is
written by hand through the core API (the downloader isn't built), the file is dropped in the
import folder and the watcher and matcher run as they do in the app. A Redownload arrives as an
Incoming track whose top Candidate is a Replacement Candidate (Accept swaps the audio under the
Library track's tags, undoably); a Missing track's file gets a pinned Library Candidate. Accept or
Reject closes the request."""

import httpx
import mutagen
import pytest
from fastapi import FastAPI
from mutagen.id3 import TCON, USLT
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.config import settings
from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.jobs import JobQueue
from bears.core.library import (
    LibraryTrack,
    download_requests,
    load_tracklist,
    register_file,
    scan_library,
)
from bears.core.library import scan as scan_module
from bears.core.library.models import DownloadRequest
from bears.core.library_edits import Edit, FileChange, apply, list_history, moves, preview, undo
from bears.core.library_edits import audio as audio_module
from bears.core.library_edits import engine as engine_module
from bears.core.models import Base
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.modules.importer import matcher, requested_files, service, watcher
from bears.modules.importer.candidate_sources import AcoustidSource
from bears.modules.importer.matcher import run_match_job
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router
from bears.modules.importer.schemas import TrackCandidate
from bears.modules.importer.watcher import ImportWatcher
from bears.tests.http_wire import recorded
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource
from bears.tests.modules.importer.test_library_candidates_http import (
    ALBUM_TAGS,
    DISCOVERY,
    DISCOVERY_KEY,
    release_reply,
)

DOOLITTLE = {
    "album": "Doolittle",
    "album_artist": "Pixies",
    "artist": "Pixies",
    "year": 1989,
}


@pytest.fixture
async def maker(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (
        jobs_module,
        scan_module,
        download_requests,
        engine_module,
        moves,
        audio_module,
        watcher,
        matcher,
    ):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await moves.stop()
    await engine.dispose()


@pytest.fixture
def music(tmp_path, monkeypatch):
    root = (tmp_path / "music").resolve()
    root.mkdir()
    monkeypatch.setattr(service.settings, "library_dir", root)
    monkeypatch.setattr(service.settings, "import_dir", tmp_path / "import")
    monkeypatch.setattr(service.settings, "db_path", tmp_path / "state" / "bears.db")
    monkeypatch.setattr(service.settings, "navidrome_username", "")
    monkeypatch.setattr(moves, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(moves, "RETRY_SECONDS", 0.01)
    (tmp_path / "import").mkdir()
    return root


@pytest.fixture(autouse=True)
def _no_navidrome_scan(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


@pytest.fixture
def queue():
    """The app's queue: runs the importer's matching; the downloader's handler does nothing (the
    tests record its arrivals by hand)."""
    fresh = JobQueue()
    fresh.register("importer.match", run_match_job)

    async def _download(payload: dict) -> None:
        return None

    fresh.register(download_requests.DOWNLOAD_JOB, _download)
    return fresh


@pytest.fixture
async def client(maker, music):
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
def library_track(music, audio_file):
    """A Doolittle track in the music folder, scanned; returns (path, track id)."""

    async def _make(title: str, number: int, ext: str = "mp3", **extra):
        path = audio_file(ext, music / f"Pixies/Doolittle/{number:02} - {title}.{ext}")
        write_tags(path, TrackTags(**{**DOOLITTLE, **extra}, title=title, track=number))
        await scan_library()
        track_id = await register_file(path)
        assert track_id is not None
        return path, track_id

    return _make


@pytest.fixture
def arrive(maker, queue, music, audio_file):
    """The downloader's part, by hand: the file lands in the import folder, its request records
    the arrival, then the watcher notices it and the matcher runs. Returns the file's path."""

    async def _arrive(request_id: int | None, name: str, ext: str = "flac", **tags):
        path = audio_file(ext, service.settings.import_dir / f"{name}.{ext}")
        write_tags(path, TrackTags(**tags))
        if request_id is not None:
            assert await download_requests.record_arrival(request_id, path)
        importer = ImportWatcher(queue)
        await importer.poll_once()
        await importer.poll_once()  # the size settled: noticed now
        while await queue._run_once():
            pass
        return path

    return _arrive


async def _redownload(maker, queue, track_id: int) -> int:
    async with maker() as session:
        return (await download_requests.request_redownload(session, queue, track_id)).id


async def _only_pending(client) -> dict:
    (pending,) = (await client.get("/api/importer/pending")).json()
    return pending


async def _request_status(maker, request_id: int) -> str:
    async with maker() as session:
        return (await session.get(DownloadRequest, request_id)).status


# --- Redownload: the Replacement Candidate ----------------------------------------------------


async def test_a_redownload_arrives_with_a_replacement_candidate_on_top(
    client, maker, queue, library_track, arrive
):
    _, track_id = await library_track("Debaser", 1)
    request_id = await _redownload(maker, queue, track_id)

    await arrive(request_id, "debaser", title="Debaser", artist="Pixies", album="Doolittle")

    pending = await _only_pending(client)
    top = pending["candidates"][0]
    assert top["source"] == "replacement"
    assert (top["title"], top["album"], top["track"]) == ("Debaser", "Doolittle", 1)
    replacement = top["replacement"]
    assert replacement["track_id"] == track_id
    assert replacement["old"]["format"] == "mp3"
    assert replacement["new"]["format"] == "flac"
    assert replacement["length_differs"] is False
    assert replacement["waiting"] is None
    assert len(pending["candidates"]) > 1  # the others are still offered below
    assert pending["chosen_candidate_id"] is None


async def _edit_confirmed(edit: Edit):
    return await apply(edit, confirm=(await preview(edit)).confirm)


async def test_accept_swaps_the_audio_in_under_the_library_tracks_tags_as_they_are_then(
    client, maker, queue, library_track, arrive
):
    old_path, track_id = await library_track("Debaser", 1)
    mp3 = mutagen.File(old_path)
    mp3.tags.add(TCON(encoding=3, text=["Alternative"]))
    mp3.tags.add(USLT(encoding=3, lang="eng", desc="", text="Got me a movie"))
    mp3.save()
    await register_file(old_path)
    request_id = await _redownload(maker, queue, track_id)
    source = await arrive(
        request_id, "debaser", title="Debaser (2004 Remaster)", artist="Pixies", album="Best Of"
    )
    flac = mutagen.File(source)
    flac["comment"] = "ripped by someone"
    flac["genre"] = "Rock"
    flac.save()
    # Edited in the Library after the file arrived: Accept writes the tags as they are now.
    await _edit_confirmed(Edit("Edit track", (FileChange(track_id, TrackTags(year=1990)),)))
    pending = await _only_pending(client)

    response = await client.post(
        f"/api/importer/pending/{pending['id']}/accept",
        json={"candidate_id": pending["candidates"][0]["id"]},
    )

    assert response.status_code == 200, response.text
    accepted = response.json()
    new_path = old_path.with_suffix(".flac")
    assert accepted["status"] == "accepted"
    assert accepted["library_path"] == str(new_path)
    assert not old_path.exists() and not source.exists()
    tags = read_tags(new_path)
    assert (tags.title, tags.album, tags.track, tags.year) == ("Debaser", "Doolittle", 1, 1990)
    raw = mutagen.File(new_path)
    assert "comment" not in raw  # the download's own tags are Leftover tags
    assert raw["genre"] == ["Alternative"]  # the Library track's
    assert raw["lyrics"] == ["Got me a movie"]
    async with maker() as session:
        row = await session.get(LibraryTrack, track_id)  # the same track, moved
        assert (row.path, row.format) == (str(new_path), "flac")
    assert await _request_status(maker, request_id) == "closed"

    entry = (await list_history())[0]
    assert entry.label == "Redownload"
    await undo(entry.id)

    assert old_path.exists() and not new_path.exists()
    assert read_tags(old_path).year == 1990
    assert mutagen.File(old_path).tags.getall("USLT")[0].text == "Got me a movie"
    async with maker() as session:
        assert (await session.get(LibraryTrack, track_id)).path == str(old_path)


async def test_accept_waits_while_the_library_track_has_a_pending_move(
    client, maker, queue, library_track, arrive, http_wire, monkeypatch
):
    old_path, track_id = await library_track("Debaser", 1)
    request_id = await _redownload(maker, queue, track_id)
    source = await arrive(request_id, "debaser", title="Debaser")
    # Navidrome is configured and still scanning: a retitle's move waits for it.
    monkeypatch.setattr(service.settings, "navidrome_username", "admin")
    monkeypatch.setattr(service.settings, "navidrome_url", "http://navidrome:4533")
    monkeypatch.setattr(service.settings, "navidrome_password", "secret")
    http_wire.respond({"subsonic-response": {"status": "ok", "scanStatus": {"scanning": True}}})
    retitle = FileChange(track_id, TrackTags(title="Debaser (Live)"), relayout=True)
    await _edit_confirmed(Edit("Edit track", (retitle,)))
    pending = await _only_pending(client)
    assert pending["candidates"][0]["replacement"]["waiting"] == "Waiting for Navidrome to rescan"

    response = await client.post(
        f"/api/importer/pending/{pending['id']}/accept",
        json={"candidate_id": pending["candidates"][0]["id"]},
    )

    assert response.status_code == 409
    assert "Waiting for Navidrome to rescan" in response.json()["detail"]
    assert source.exists() and old_path.exists()
    assert await _request_status(maker, request_id) == "arrived"


# --- Missing track: the pinned Library Candidate ----------------------------------------------


@pytest.fixture
def discovery(music, audio_file, maker, http_wire):
    """*Discovery* in the Library, linked by its tags, tracklist cached, track 1 missing."""

    async def _make():
        for n, title in [(2, "Aerodynamic"), (3, "Digital Love")]:
            path = audio_file("flac", music / f"Daft Punk/Discovery/{n:02} - {title}.flac")
            write_tags(
                path,
                TrackTags(
                    **ALBUM_TAGS,
                    title=title,
                    track=n,
                    musicbrainz_releasetrackid=f"{DISCOVERY}-rt-{n}",
                ),
            )
        await scan_library()
        http_wire.respond(release_reply(DISCOVERY))
        async with maker() as session:
            await load_tracklist(session, DISCOVERY_KEY)

    return _make


async def _request_missing(maker, queue, release_track_id: str) -> int:
    async with maker() as session:
        (request,) = await download_requests.request_missing(
            session, queue, DISCOVERY_KEY, [release_track_id]
        )
        return request.id


async def test_a_missing_tracks_file_gets_a_pinned_library_candidate_that_fills_it(
    client, maker, queue, discovery, arrive, music
):
    await discovery()
    request_id = await _request_missing(maker, queue, f"{DISCOVERY}-rt-1")
    # Tags that ordinary fit wouldn't place on Discovery at all.
    await arrive(request_id, "01 unknown", title="omt (live bootleg)", artist="DP")

    pending = await _only_pending(client)
    top = pending["candidates"][0]
    assert top["source"] == "library"
    assert top["library_fit"]["requested"] is True
    assert top["library_fit"]["kind"] == "fills"
    assert top["library_fit"]["length_differs"] is True  # 320 s on the tracklist, not 1 s
    assert (top["title"], top["album"], top["track"]) == ("One More Time", "Discovery", 1)

    response = await client.post(f"/api/importer/pending/{pending['id']}/accept", json={})

    assert response.status_code == 200, response.text
    placed = music / "Daft Punk/Discovery/01 - One More Time.flac"
    assert response.json()["library_path"] == str(placed)
    tags = read_tags(placed)
    assert (tags.title, tags.track, tags.musicbrainz_trackid) == ("One More Time", 1, "rec-omt")
    assert (tags.album, tags.musicbrainz_albumid) == ("Discovery", DISCOVERY)
    assert await _request_status(maker, request_id) == "closed"
    async with maker() as session:
        assert await download_requests.missing_tracks(session, DISCOVERY_KEY) == []


# --- Reject, and requests whose target is gone ------------------------------------------------


async def test_reject_closes_the_request(client, maker, queue, library_track, arrive):
    _, track_id = await library_track("Debaser", 1)
    request_id = await _redownload(maker, queue, track_id)
    await arrive(request_id, "debaser", title="Debaser")
    pending = await _only_pending(client)

    response = await client.post(f"/api/importer/pending/{pending['id']}/reject")

    assert response.status_code == 200, response.text
    assert await _request_status(maker, request_id) == "closed"


async def _request_from_discovery(maker, queue, recording_id: str | None = None) -> int:
    async with maker() as session:
        request = await download_requests.request_discovery(
            session,
            queue,
            artist="Pixies",
            title="Debaser",
            album="Doolittle",
            duration=172,
            recording_id=recording_id,
        )
        return request.id


@pytest.mark.parametrize("action", ["accept", "reject"])
async def test_a_discovery_request_arrives_as_an_ordinary_incoming_track_and_closes(
    client, maker, queue, arrive, action
):
    request_id = await _request_from_discovery(maker, queue)
    await arrive(request_id, "debaser", title="Debaser", artist="Pixies", album="Doolittle")

    pending = await _only_pending(client)
    assert all(c["source"] not in ("replacement", "library") for c in pending["candidates"])
    async with maker() as session:
        row = await session.get(PendingImport, pending["id"])
        assert await requested_files.requested_candidate(session, row) is None

    response = await client.post(f"/api/importer/pending/{pending['id']}/{action}", json={})

    assert response.status_code == 200, response.text
    assert await _request_status(maker, request_id) == "closed"


async def test_a_file_whose_library_track_is_gone_is_an_ordinary_incoming_track(
    client, maker, queue, library_track, arrive
):
    old_path, track_id = await library_track("Debaser", 1)
    request_id = await _redownload(maker, queue, track_id)
    await arrive(request_id, "debaser", title="Debaser")

    old_path.unlink()
    await scan_library()  # the track is gone: its request is cancelled

    assert await _request_status(maker, request_id) == "cancelled"

    pending = await _only_pending(client)
    assert all(c["source"] != "replacement" for c in pending["candidates"])


async def test_a_replacements_target_is_the_library_tracks_place_not_a_collision(
    client, maker, queue, library_track, arrive
):
    old_path, track_id = await library_track("Debaser", 1, ext="flac")
    request_id = await _redownload(maker, queue, track_id)
    await arrive(request_id, "debaser", title="Debaser")
    pending = await _only_pending(client)

    response = await client.post(
        f"/api/importer/pending/{pending['id']}/library-target",
        json={"candidate_id": pending["candidates"][0]["id"]},
    )

    assert response.status_code == 200, response.text
    target = response.json()
    assert target["target_path"] == str(old_path)
    assert target["exists"] is False


# --- A Discovery request with a recording id: its Candidate first (issue 40) ------------------

# AcoustID hears Nine Inch Nails, "999,999" (recorded replies, as in test_candidate_sources.py).
NIN_RECORDING = "30f3f33e-8d0c-4e69-8539-cbd701d18f28"
NIN_RELEASE = "12b57d46-a192-499e-a91f-7da66790a1c1"
# Manual-env recording E: Kevin MacLeod, "Gymnopedie No 1", on Pretentious Game OST.
GYMNOPEDIE = "5b9b9d94-82df-44c7-bfa9-9e02ee0905ca"
NOT_PICKED = "This doesn't sound like the recording you picked in Discovery."

# The text search's best hit, more confident than anything AcoustID says.
SEARCH_HIT = TrackCandidate(
    source="itunes",
    confidence=1.0,
    title="999,999",
    artist="Nine Inch Nails",
    album="Something Else",
)


def _services(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.acoustid.org":
        return httpx.Response(200, json=recorded("acoustid/lookup"))
    if request.url.path == f"/ws/2/recording/{NIN_RECORDING}":
        return httpx.Response(200, json=recorded("musicbrainz/lookup_recording"))
    if request.url.path == f"/ws/2/recording/{GYMNOPEDIE}":
        return httpx.Response(200, json=recorded("musicbrainz/lookup_recording_e"))
    return httpx.Response(404)


def _fingerprint(_path) -> tuple[int, str]:
    request = recorded("acoustid/lookup_request")
    return request["duration"], request["fingerprint"]


@pytest.fixture
def sources(candidate_sources, http_wire, monkeypatch):
    """AcoustID (fingerprinting faked, its service and MusicBrainz on the wire) when `acoustid`,
    and a text search whose one hit would otherwise come first."""

    def _use(*, acoustid: bool = True) -> None:
        monkeypatch.setattr(settings, "acoustid_user_key", "testkey" if acoustid else "")
        http_wire.respond(_services)
        candidate_sources(
            identify=(AcoustidSource(fingerprint_file=_fingerprint, album_tag=lambda _p: None),),
            match_search=(FakeCandidateSource(search_results=[SEARCH_HIT]),),
        )

    return _use


async def _discovery_file(maker, queue, arrive, recording_id: str | None) -> None:
    request_id = await _request_from_discovery(maker, queue, recording_id)
    await arrive(request_id, "999999", title="999,999", artist="Nine Inch Nails")


async def test_the_picked_recording_that_acoustid_hears_is_the_first_candidate(
    client, maker, queue, arrive, sources
):
    sources()
    await _discovery_file(maker, queue, arrive, NIN_RECORDING)

    pending = await _only_pending(client)
    first = pending["candidates"][0]
    assert (first["source"], first["musicbrainz_trackid"]) == (
        "acoustid+musicbrainz",
        NIN_RECORDING,
    )
    assert first["musicbrainz_albumid"] == NIN_RELEASE  # its Release chosen as ever
    assert any(c["source"] == "itunes" for c in pending["candidates"])
    assert pending["review_warnings"] == []
    assert pending["chosen_candidate_id"] is None  # not pinned: nothing picked for the user


async def test_a_picked_recording_no_source_proposed_is_looked_up_and_first(
    client, maker, queue, arrive, sources, http_wire
):
    sources(acoustid=False)
    await _discovery_file(maker, queue, arrive, GYMNOPEDIE)

    pending = await _only_pending(client)
    first = pending["candidates"][0]
    assert (first["source"], first["musicbrainz_trackid"]) == ("musicbrainz", GYMNOPEDIE)
    assert (first["title"], first["artist"], first["album"]) == (
        "Gymnopedie No 1",
        "Kevin MacLeod",
        "Pretentious Game OST",
    )
    assert pending["review_warnings"] == []
    # Looked up once, when matching: serving the row asks nothing.
    lookups = [r for r in http_wire.requests if r.url.path.startswith("/ws/2/recording/")]
    assert len(lookups) == 1
    await _only_pending(client)
    assert len([r for r in http_wire.requests if r.url.path.startswith("/ws/2/recording/")]) == 1


async def test_a_picked_recording_acoustid_doesnt_hear_isnt_first_and_is_pointed_out(
    client, maker, queue, arrive, sources
):
    sources()
    await _discovery_file(maker, queue, arrive, GYMNOPEDIE)

    pending = await _only_pending(client)
    candidates = pending["candidates"]
    assert [c["source"] for c in candidates[:2]] == ["itunes", "acoustid+musicbrainz"]  # as ever
    assert candidates[1]["musicbrainz_trackid"] == NIN_RECORDING
    assert any(c["musicbrainz_trackid"] == GYMNOPEDIE for c in candidates[1:])  # still offered
    assert pending["review_warnings"] == [NOT_PICKED]


async def test_a_discovery_request_without_a_recording_id_keeps_the_usual_order(
    client, maker, queue, arrive, sources, http_wire
):
    sources(acoustid=False)
    await _discovery_file(maker, queue, arrive, None)

    pending = await _only_pending(client)
    assert pending["candidates"][0]["source"] == "itunes"
    assert pending["review_warnings"] == []
    assert not [r for r in http_wire.requests if r.url.path.startswith("/ws/2/recording/")]


async def test_a_track_whose_acoustid_key_is_refused_still_gets_its_other_candidates(
    client, maker, queue, arrive, sources, http_wire, caplog
):
    sources()
    refused = {"status": "error", "error": {"code": 21, "message": "user key required"}}
    http_wire.respond(
        lambda request: (
            httpx.Response(400, json=refused)
            if request.url.host == "api.acoustid.org"
            else _services(request)
        )
    )
    await _discovery_file(maker, queue, arrive, None)

    pending = await _only_pending(client)
    sources_seen = {c["source"] for c in pending["candidates"]}
    assert "itunes" in sources_seen
    assert "acoustid+musicbrainz" not in sources_seen
    # One warning, naming AcoustID's error code.
    (warning,) = [r.getMessage() for r in caplog.records if "AcoustID" in r.getMessage()]
    assert "error 21" in warning
