"""BEARS_DISABLED_MODULES: a disabled module's routes 404, its jobs aren't run and its timers
don't start, and the other modules stop offering what it does (no Download requests without the
downloader). The setting is read when the app is imported, so the app starts in a process of its
own, its lifespan entered as uvicorn would."""

import json
import os
import subprocess
import sys
from pathlib import Path

from starlette.applications import Starlette
from starlette.testclient import TestClient

import bears
from bears.main import SPAStaticFiles

_BACKEND = Path(bears.__file__).resolve().parents[1]
ALL = "discovery,downloader,importer,library,audio_editor"

_PROBE = """
import json
from fastapi.testclient import TestClient
from bears.core.library.download_requests import downloads_available
from bears.main import app, job_queue
paths = {
    "discovery": "/api/discovery/status",
    "downloader": "/api/downloader/settings",
    "importer": "/api/importer/status",
    "library": "/api/library/status",
    "audio_editor": "/api/audio-editor/status",
}
with TestClient(app, base_url="http://localhost") as client:  # Host allowlist: not testserver
    print(json.dumps({
        "modules": client.get("/api/modules").json(),
        "status": {name: client.get(path).status_code for name, path in paths.items()},
        "settings": client.get("/api/settings").status_code,
        "downloads_offered": downloads_available(job_queue),
        "background": app.state.background,
    }))
"""


def _app_with(tmp_path, disabled: str) -> dict:
    for folder in ("import", "library", "downloads"):
        (tmp_path / folder).mkdir(exist_ok=True)
    result = subprocess.run(
        [sys.executable, "-c", _PROBE],
        env={
            **os.environ,
            "PYTHONPATH": str(_BACKEND),
            "BEARS_DB_PATH": str(tmp_path / "bears.db"),
            "BEARS_IMPORT_DIR": str(tmp_path / "import"),
            "BEARS_LIBRARY_DIR": str(tmp_path / "library"),
            "BEARS_DOWNLOADS_DIR": str(tmp_path / "downloads"),
            # Port 9 refuses at once: nothing leaves the machine.
            "BEARS_NAVIDROME_URL": "http://127.0.0.1:9",
            "BEARS_NAVIDROME_USERNAME": "test",
            "BEARS_NAVIDROME_PASSWORD": "test",
            "BEARS_SLSKD_URL": "",
            "BEARS_DISABLED_MODULES": disabled,
        },
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout.splitlines()[-1])


def test_with_every_module_disabled_only_the_core_runs(tmp_path):
    found = _app_with(tmp_path, ALL)

    assert found == {
        "modules": {
            "discovery": False,
            "downloader": False,
            "importer": False,
            "library": False,
            "audio_editor": False,
        },
        "status": {
            "discovery": 404,
            "downloader": 404,
            "importer": 404,
            "library": 404,
            "audio_editor": 404,
        },
        "settings": 200,
        "downloads_offered": False,
        "background": ["library scans", "set-aside purge"],
    }


def test_disabling_the_downloader_leaves_the_rest_on_and_offers_no_downloads(tmp_path):
    found = _app_with(tmp_path, "downloader")

    assert found["status"] == {
        "discovery": 200,
        "downloader": 404,
        "importer": 200,
        "library": 200,
        "audio_editor": 200,
    }
    assert found["downloads_offered"] is False
    assert "downloader supervisor" not in found["background"]
    assert "import watcher" in found["background"]


def test_with_nothing_disabled_downloads_are_offered(tmp_path):
    found = _app_with(tmp_path, "")

    assert all(found["modules"].values())
    assert found["downloads_offered"] is True


def test_an_unmatched_api_path_is_a_404_beside_the_frontend(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html>")
    app = Starlette()
    app.mount("/", SPAStaticFiles(directory=tmp_path, html=True))
    client = TestClient(app)

    assert client.get("/api/library/albums").status_code == 404
    assert client.get("/library").status_code == 200  # a page: the app's index.html
