import shutil
import subprocess
from pathlib import Path

import pytest

from bears.config import Settings, settings
from bears.core import http
from bears.core.metadata_apis import acoustid, listenbrainz
from bears.tests.http_wire import Wire

AUDIO_FIXTURES = Path(__file__).parent / "fixtures" / "audio"


@pytest.fixture(autouse=True)
def _no_env_file(request, monkeypatch, tmp_path):
    """The app's `settings` as if there were no `.env`: the developer's (BEARS_NAVIDROME_URL,
    BEARS_DISCOGS_TOKEN...) would otherwise change what tests see. Live tests (`-m live`) keep it:
    that's where they get the real keys."""
    if request.node.get_closest_marker("live"):
        return
    for name, value in Settings(_env_file=None):
        monkeypatch.setattr(settings, name, value)
    # Bears' state folder (the database's folder: set-aside files, Chosen covers, cookies) under
    # the test's own folder, never the default `/app/state`. Not made here: a test's own
    # `state_dir` fixture makes the same folder.
    monkeypatch.setattr(settings, "db_path", tmp_path / "state" / "bears.db")
    # The suite's HTTP clients talk to `http://test`, a name the Host allowlist would refuse.
    monkeypatch.setattr(settings, "allowed_hosts", "test")
    # Nor does a refused AcoustID key carry over from the test before.
    acoustid.forget_key_state()


@pytest.fixture
def audio_file(tmp_path):
    """Copy a committed silent audio fixture (by extension, e.g. "mp3") to a fresh path."""

    def _make(ext: str, dest: Path | None = None) -> Path:
        dest = dest or tmp_path / f"track.{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(AUDIO_FIXTURES / f"silent.{ext}", dest)
        return dest

    return _make


@pytest.fixture
def tone_file(tmp_path):
    """Generate a 3-second sine tone with ffmpeg (by extension, e.g. "flac") at `volume` (linear,
    1.0 = the sine source's own level), for tests that need audio with real loudness."""

    def _make(ext: str, volume: float = 1.0, dest: Path | None = None) -> Path:
        dest = dest or tmp_path / f"tone.{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-loglevel", "error", "-nostdin", "-y",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                "-af", f"volume={volume}", "-map_metadata", "-1", str(dest),
            ],
            check=True,
        )  # fmt: skip
        return dest

    return _make


@pytest.fixture(autouse=True)
def http_wire(request, monkeypatch):
    """Every outbound request goes to a `Wire` instead of the network (see tests/http_wire.py);
    a request nobody set a reply for fails the test. Live tests (`-m live`) are left online."""
    if request.node.get_closest_marker("live"):
        yield None
        return
    wire = Wire()
    http.set_transport(wire.transport)
    # No waiting between calls unless a test asks for it (tests/core/test_outbound_pacing.py).
    http.set_pacing(http.Pacing())
    monkeypatch.setattr(listenbrainz, "RETRY_PAUSE_S", 0)

    # Every name is a public address (example.com's), never looked up.
    async def resolve_host(host: str) -> list[str]:
        return ["93.184.215.14"]

    monkeypatch.setattr(http, "resolve_host", resolve_host)
    try:
        yield wire
    finally:
        http.set_transport(None)
        http.set_pacing(None)
    if wire.unanswered:
        pytest.fail(
            "the test tried to go online: "
            + ", ".join(f"{r.method} {r.url}" for r in wire.unanswered)
        )
