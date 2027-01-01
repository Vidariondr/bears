"""Fixtures for the downloader's tests: a database, the folders, the app's job queue with the real
`download.request` handler, a fake slskd answering from the recorded replies, a clock that
doesn't wait, and a running supervisor."""

import asyncio
import copy
import json
import re
import shutil
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.config import settings
from bears.core import db
from bears.core import jobs as jobs_module
from bears.core.db import get_session, make_engine
from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app
from bears.modules.discovery import listenbrainz_check
from bears.modules.downloader import clock, user_settings, youtube_port
from bears.modules.downloader.admit import register_download_job
from bears.modules.downloader.supervisor import Supervisor
from bears.modules.downloader.youtube_port import (
    Fetched,
    Playlist,
    VideoDetails,
    YouTubeFailed,
    YouTubeOption,
)
from bears.tests.conftest import AUDIO_FIXTURES
from bears.tests.http_wire import recorded

FAKE_SLSKD_URL = "http://slskd.test"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (db, jobs_module, scan_module, download_requests, listenbrainz_check):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch) -> Path:
    """Bears' state folder (where the YouTube cookies file is kept), empty for each test."""
    monkeypatch.setattr(settings, "db_path", tmp_path / "state" / "bears.db")
    return settings.state_dir


@pytest.fixture
def folders(tmp_path, monkeypatch) -> dict[str, Path]:
    paths = {name: tmp_path / name for name in ("music", "import", "downloads")}
    for path in paths.values():
        path.mkdir()
    monkeypatch.setattr(settings, "library_dir", paths["music"])
    monkeypatch.setattr(settings, "import_dir", paths["import"])
    monkeypatch.setattr(settings, "downloads_dir", paths["downloads"])
    monkeypatch.setattr(settings, "slskd_url", FAKE_SLSKD_URL)
    monkeypatch.setattr(settings, "slskd_api_key", "test-key-0123456789")  # gitleaks:allow
    return paths


@pytest.fixture
def track(folders, audio_file):
    """Makes a Library track file with the tags given (scan it to add it to the Library)."""

    def _make(relpath: str, **tags):
        path = audio_file("mp3", dest=folders["music"] / relpath)
        write_tags(path, TrackTags(**tags))
        return path

    return _make


@pytest.fixture
def queue(monkeypatch):
    """A fresh job queue on the app, with the real `download.request` handler."""
    fresh = JobQueue()
    monkeypatch.setattr(download_requests, "_queue", None)
    download_requests.register_download_requests(fresh)
    register_download_job(fresh)
    listenbrainz_check.register_refresh_job(fresh)
    # Not monkeypatch: Starlette's State keeps its attributes in a dict monkeypatch can't restore.
    before = app.state.job_queue
    app.state.job_queue = fresh
    yield fresh
    app.state.job_queue = before


@pytest.fixture
async def client(session_maker, queue, folders):
    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


class FakeClock:
    """Time stands still until `advance`; sleeping only lets the other tasks run."""

    def __init__(self) -> None:
        self.time = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.time

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(0.002)

    def advance(self, **delta) -> None:
        self.time += timedelta(**delta)


@pytest.fixture
def fake_clock():
    fake = FakeClock()
    clock.set_clock(fake)
    yield fake
    clock.set_clock(None)


class FakeSlskd:
    """slskd as the recordings in `fixtures/http/slskd/` show it. Searches answer `responses`
    (the recorded "a-ha Take On Me" ones unless a test sets others); transfers wait in the peer's
    queue until the test moves them on (`start`, `finish`, `reject`). `finish` writes the file
    where slskd would: `<downloads folder>/<destination>/<remote file name>`."""

    def __init__(self, downloads: Path) -> None:
        self.downloads = downloads
        self.responses: list[dict] = recorded("slskd/search_responses")
        # Answers for particular search texts (the others get `responses`).
        self.responses_for: dict[str, list[dict]] = {}
        self.searches: list[str] = []
        # How many searches were deleted from slskd (every one should be, once read).
        self.deleted_searches = 0
        # Searches keep collecting responses (never complete) while this is set.
        self.searching = False
        self.transfers: dict[str, dict] = {}  # id -> the transfer as slskd reports it
        self.destinations: dict[str, str] = {}
        self.cancelled: list[str] = []
        self.offline: set[str] = set()
        # Peers slskd couldn't reach in time: peer -> how many more asks answer slskd's 500 "The
        # wait timed out after 5000 milliseconds" (as seen for real at issue #31's triage).
        self.not_answering: dict[str, int] = {}
        # How many times Bears asked slskd for a file (enqueue POSTs, turned down or not).
        self.asks = 0
        # Every transfer finishes as soon as it's asked about.
        self.finish_at_once = False
        self.other = None  # a handler for any other service's requests
        # Which requests can't reach slskd: none unless a test says otherwise.
        self.unreachable: Callable[[httpx.Request], bool] = lambda request: False
        # Whether slskd is logged in to Soulseek: while it isn't, it refuses searches and enqueues
        # as slskd 0.26.2 does. `lapse_during_search`: the next search started logs it out
        # (the search then ends at once with no responses, as recorded).
        self.logged_in = True
        self.lapse_during_search = False
        self._lapsed: set[str] = set()  # the searches a lapse ended
        # How many times Bears asked for slskd's server state; `on_server_check` runs on each ask
        # (a test moves its fake clock on there, or ends the trouble).
        self.server_checks = 0
        self.on_server_check: Callable[[], None] | None = None
        # Runs first on every request; a reply it returns (or an error it raises) stands in for
        # slskd's own.
        self.intercept: Callable[[httpx.Request], httpx.Response | None] = lambda request: None

    def handle(self, request: httpx.Request) -> httpx.Response:
        if not str(request.url).startswith(FAKE_SLSKD_URL):
            assert self.other is not None, f"unexpected request {request.url}"
            return self.other(request)
        path, method = request.url.path, request.method
        if path == "/api/v0/server":
            self.server_checks += 1
            if self.on_server_check is not None:
                self.on_server_check()
        if (intercepted := self.intercept(request)) is not None:
            return intercepted
        if self.unreachable(request):
            raise httpx.ConnectError("slskd isn't there", request=request)
        if path == "/api/v0/server":
            state = "server_logged_in" if self.logged_in else "server_disconnected"
            return httpx.Response(200, json=recorded(f"slskd/{state}"))
        if path == "/api/v0/searches" and method == "POST":
            if not self.logged_in:
                return httpx.Response(409, json=recorded("slskd/search_refused_logged_out"))
            self.searches.append(json.loads(request.content)["searchText"])
            # Each search its own id (the n-th search's index), as slskd gives.
            search_id = str(len(self.searches) - 1)
            if self.lapse_during_search:
                self.lapse_during_search, self.logged_in = False, False
                self._lapsed.add(search_id)
            started = recorded("slskd/search_started") | {"id": search_id}
            return httpx.Response(200, json=started)
        if match := re.fullmatch(r"/api/v0/searches/([^/]+)", path):
            if method == "DELETE":
                self.deleted_searches += 1
                return httpx.Response(204)
            if match.group(1) in self._lapsed:
                reply = recorded("slskd/search_disconnected_midway")
            elif self.searching:
                reply = recorded("slskd/search_started")
            else:
                reply = recorded("slskd/search_complete")
            return httpx.Response(200, json=reply | {"id": match.group(1)})
        if match := re.fullmatch(r"/api/v0/searches/([^/]+)/responses", path):
            if match.group(1) in self._lapsed:
                return httpx.Response(200, json=[])
            text = self.searches[int(match.group(1))]
            return httpx.Response(200, json=self.responses_for.get(text, self.responses))
        if path == "/api/v0/transfers/downloads/batches" and method == "POST":
            self.asks += 1
            return self._enqueue(request)
        if match := re.fullmatch(r"/api/v0/transfers/downloads/([^/]+)", path):
            return self._peer_downloads(match.group(1))
        if match := re.fullmatch(r"/api/v0/transfers/downloads/([^/]+)/([^/]+)", path):
            transfer_id = match.group(2)
            transfer = self.transfers.get(transfer_id)
            if method == "DELETE":
                self.cancelled.append(transfer_id)
                if transfer is not None:
                    transfer["removed"] = True
                return httpx.Response(204)
            if transfer is None:
                return httpx.Response(404)
            if self.finish_at_once and not transfer["state"].startswith("Completed"):
                self.finish(transfer_id)
            return httpx.Response(200, json=transfer)
        raise AssertionError(f"the fake slskd doesn't know {method} {path}")

    def _enqueue(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        username = body["username"]
        if not self.logged_in:
            return httpx.Response(500, json=recorded("slskd/enqueue_refused_logged_out"))
        if username in self.offline:
            return httpx.Response(404, json=f"User {username} appears to be offline")
        if self.not_answering.get(username, 0) > 0:
            self.not_answering[username] -= 1
            return httpx.Response(500, json="The wait timed out after 5000 milliseconds")
        (file,) = body["files"]
        same = [
            t
            for t in self.transfers.values()
            if (t["username"], t["filename"]) == (username, file["filename"]) and not t["removed"]
        ]
        if any(not t["state"].startswith("Completed") for t in same):
            # As slskd 0.26.2 answers it: no new transfer, the open one runs on.
            skipped = copy.deepcopy(recorded("slskd/enqueue_already_in_progress"))
            skipped["batch"] |= {"username": username, "options": body["options"]}
            skipped["failures"][0]["filename"] = file["filename"]
            return httpx.Response(200, json=skipped)
        finished = [t for t in same if "Succeeded" in t["state"]]
        transfer_id = f"transfer-{len(self.transfers) + 1}"
        transfer = copy.deepcopy(recorded("slskd/transfer_queued_remotely"))
        transfer |= {
            "id": transfer_id,
            "username": username,
            "filename": file["filename"],
            "size": file["size"],
            "bytesRemaining": file["size"],
        }
        if finished:
            # The peer turns a file it already sent down, and slskd drops the finished transfer.
            rejected = recorded("slskd/transfer_rejected_finished")
            transfer |= {"state": rejected["state"], "exception": rejected["exception"]}
            for earlier in finished:
                earlier["removed"] = True
        self.transfers[transfer_id] = transfer
        self.destinations[transfer_id] = body["options"]["destination"]
        reply = copy.deepcopy(recorded("slskd/enqueue_batch"))
        reply["batch"]["username"] = username
        reply["batch"]["transfers"] = [transfer | {"state": "Queued, Locally"}]
        return httpx.Response(201, json=reply)

    def _peer_downloads(self, username: str) -> httpx.Response:
        """A peer's downloads as slskd lists them (removed ones left out), grouped by the peer's
        folder; 404 when there are none."""
        folders: dict[str, list[dict]] = {}
        for transfer in self.transfers.values():
            if transfer["username"] == username and not transfer["removed"]:
                folder = re.split(r"[\\/](?=[^\\/]*$)", transfer["filename"])[0]
                folders.setdefault(folder, []).append(transfer)
        if not folders:
            return httpx.Response(404)
        listed = copy.deepcopy(recorded("slskd/peer_downloads"))
        (shape,) = listed["directories"]
        listed["username"] = username
        listed["directories"] = [
            shape | {"directory": folder, "fileCount": len(files), "files": files}
            for folder, files in folders.items()
        ]
        return httpx.Response(200, json=listed)

    def holds(self, username: str, filename: str, destination: str, **values) -> str:
        """A transfer slskd already holds (left from before), waiting in the peer's queue unless
        `values` say otherwise; returns its id."""
        transfer_id = f"transfer-{len(self.transfers) + 1}"
        transfer = copy.deepcopy(recorded("slskd/transfer_queued_remotely"))
        transfer |= {"id": transfer_id, "username": username, "filename": filename, **values}
        self.transfers[transfer_id] = transfer
        self.destinations[transfer_id] = destination
        return transfer_id

    # --- Moving transfers on ----------------------------------------------------------------

    def only_transfer(self) -> str:
        (transfer_id,) = self.transfers
        return transfer_id

    def start(self, transfer_id: str, done: int, speed: float = 1_000_000) -> None:
        transfer = self.transfers[transfer_id]
        transfer |= {
            "state": "InProgress",
            "bytesTransferred": done,
            "averageSpeed": speed,
            "percentComplete": 100 * done / transfer["size"],
        }

    def finish(self, transfer_id: str) -> Path:
        transfer = self.transfers[transfer_id]
        name = re.split(r"[\\/]", transfer["filename"])[-1]
        path = self.downloads / self.destinations[transfer_id] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(AUDIO_FIXTURES / "silent.mp3", path)
        done = recorded("slskd/transfer_completed_succeeded")
        transfer |= {
            "state": done["state"],
            "bytesTransferred": transfer["size"],
            "bytesRemaining": 0,
            "percentComplete": 100,
        }
        return path

    def reject(self, transfer_id: str) -> None:
        rejected = recorded("slskd/transfer_completed_rejected")
        self.transfers[transfer_id] |= {
            "state": rejected["state"],
            "exception": rejected["exception"],
        }


@pytest.fixture
def slskd(http_wire, folders) -> FakeSlskd:
    fake = FakeSlskd(folders["downloads"])
    http_wire.respond(fake.handle)
    return fake


@pytest.fixture
async def supervisor(session_maker, folders, fake_clock):
    """The downloader supervisor, running as it does in the app (stopped at the end)."""
    running = Supervisor()
    running.start()
    yield running
    await running.stop()


def video(
    video_id: str, title: str, *, duration: float | None = 228, music=False, channel="a-ha"
) -> YouTubeOption:
    return YouTubeOption(
        id=video_id,
        title=title,
        channel=channel,
        duration=duration,
        thumbnail=f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        url=f"https://www.youtube.com/watch?v={video_id}",
        music=music,
    )


def details(
    video_id: str, title: str, *, channel: str | None = "a-ha", duration: float | None = 228, **more
) -> VideoDetails:
    return VideoDetails(id=video_id, title=title, channel=channel, duration=duration, **more)


class FakeYouTube:
    """YouTube as the port shows it: `music` and `plain` are what each search finds (best
    first); `videos` (by id) and `playlists` (by list id) what reading a pasted link finds,
    `unreadable` why reading one fails. A fetch writes a small file named after the video into
    the folder it's given, unless `failing` says why not."""

    def __init__(self) -> None:
        self.music: list[YouTubeOption] = [
            video("musicA", "Take On Me", music=True),
            video("musicB", "Take On Me (2015 Remaster)", duration=226, music=True),
        ]
        self.plain: list[YouTubeOption] = [
            video("musicA", "a-ha - Take On Me (Official Video)"),  # the same video again
            video("plainC", "a-ha - Take On Me (Official Video) [4K]", duration=244),
            video("plainD", "Take On Me (Live)", duration=260),
            video("plainE", "Take on me - cover", duration=200),
            video("plainF", "Take On Me lyrics", duration=229),
        ]
        self.videos: dict[str, VideoDetails] = {}
        self.playlists: dict[str, Playlist] = {}
        self.unreadable: str | None = None
        self.read: list[str] = []  # the links read, videos and playlists
        self.searches: list[tuple[str, int, bool]] = []
        # The cookies file each search and fetch was given, as its text (None without one).
        self.cookies: list[str | None] = []
        self.fetched: list[str] = []
        self.failing: str | None = None
        # A fetch that says it's done but leaves no file (something went wrong after it).
        self.lose_file = False
        # Whether a fetch was told to stop (and did).
        self.stopped = False
        # Fetches wait until this is set (for looking at the page while one runs).
        self.release = asyncio.Event()
        self.release.set()

    async def search(
        self, query: str, count: int, *, music: bool, cookies: Path | None
    ) -> list[YouTubeOption]:
        self.cookies.append(cookies.read_text() if cookies else None)
        self.searches.append((query, count, music))
        return (self.music if music else self.plain)[:count]

    async def video(self, url: str, *, cookies: Path | None) -> VideoDetails:
        self.read.append(url)
        video_id = url.rsplit("=", 1)[-1]
        if self.unreadable is not None or video_id not in self.videos:
            raise YouTubeFailed(self.unreadable or "This video isn't available.")
        return self.videos[video_id]

    async def playlist(self, url: str, *, cookies: Path | None) -> Playlist:
        self.read.append(url)
        list_id = url.rsplit("=", 1)[-1]
        if self.unreadable is not None or list_id not in self.playlists:
            raise YouTubeFailed(self.unreadable or "This playlist is private or was removed.")
        return self.playlists[list_id]

    async def fetch(
        self, url: str, folder: Path, *, cookies: Path | None, stop: threading.Event
    ) -> Fetched:
        self.cookies.append(cookies.read_text() if cookies else None)
        self.fetched.append(url)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{url.rsplit('=', 1)[-1]}.opus"
        (folder / f"{path.name}.part").write_bytes(b"OggS half")  # what has arrived so far
        while not self.release.is_set():
            if stop.is_set():
                self.stopped = True
                raise YouTubeFailed("Stopped.")
            await asyncio.sleep(0.002)
        if self.failing is not None:
            raise YouTubeFailed(self.failing)
        (folder / f"{path.name}.part").unlink()
        if not self.lose_file:
            path.write_bytes(b"OggS fake opus")
        video_id = path.stem
        return Fetched(path, self.videos.get(video_id) or details(video_id, video_id))


class NoYouTube:
    """Stands in for yt-dlp in a test without `youtube`: reaching YouTube fails the test."""

    async def search(self, query, count, *, music, cookies):
        raise AssertionError("this test didn't expect a YouTube search")

    async def video(self, url, *, cookies):
        raise AssertionError("this test didn't expect a pasted video")

    async def playlist(self, url, *, cookies):
        raise AssertionError("this test didn't expect a pasted playlist")

    async def fetch(self, url, folder, *, cookies, stop):
        raise AssertionError("this test didn't expect a YouTube download")


@pytest.fixture(autouse=True)
def _no_real_youtube():
    youtube_port.set_youtube(NoYouTube())
    yield
    youtube_port.set_youtube(None)


@pytest.fixture
def youtube(_no_real_youtube):
    fake = FakeYouTube()
    youtube_port.set_youtube(fake)
    return fake


@pytest.fixture
async def soulseek_only(session_maker):
    """YouTube left out of the source order: a request Soulseek can't fill fails."""
    await user_settings.set_source_order(["soulseek"])
