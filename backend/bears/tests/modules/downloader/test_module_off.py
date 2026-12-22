"""With the downloader turned off (`BEARS_MODULE_DOWNLOADER_ENABLED=false`) none of it is there:
its API isn't served and nothing fulfils Download requests, so the Library and Discovery offer
none. The flag is read when the app is imported, so the app is imported in a process of its
own."""

import json
import os
import subprocess
import sys
from pathlib import Path

import bears

_BACKEND = Path(bears.__file__).resolve().parents[1]

_PROBE = """
import json
from bears.core.library.download_requests import downloads_available
from bears.main import app, job_queue
paths = app.openapi()["paths"]
print(json.dumps({
    "downloader_routes": sorted(p for p in paths if p.startswith("/api/downloader")),
    "library_routes": any(p.startswith("/api/library") for p in paths),
    "downloads_offered": downloads_available(job_queue),
}))
"""


def _app_with(tmp_path, **env) -> dict:
    result = subprocess.run(
        [sys.executable, "-c", _PROBE],
        env={
            **os.environ,
            "PYTHONPATH": str(_BACKEND),
            "BEARS_DB_PATH": str(tmp_path / "bears.db"),
            **env,
        },
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout.splitlines()[-1])


def test_with_the_downloader_off_its_api_and_its_handler_are_absent(tmp_path):
    assert _app_with(tmp_path, BEARS_MODULE_DOWNLOADER_ENABLED="false") == {
        "downloader_routes": [],
        "library_routes": True,
        "downloads_offered": False,
    }


def test_with_the_downloader_on_both_are_there(tmp_path):
    found = _app_with(tmp_path, BEARS_MODULE_DOWNLOADER_ENABLED="true")

    assert "/api/downloader/requests" in found["downloader_routes"]
    assert found["downloads_offered"] is True
