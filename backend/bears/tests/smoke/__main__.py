"""The browser smoke check: `scripts/smoke-check` (see CLAUDE.md's Testing section).

Starts the real app (`server.py`, with the fake Candidate sources) on a free port against a
throwaway import folder, library and database filled with generated audio, serves the existing
`frontend/dist` build, and runs every check headless in Chromium. Offline and deterministic:
nothing leaves the machine, and nothing depends on leftovers from an earlier run. Exits non-zero
on any failure, listing each with its group, page and step.

Checks find elements by a `data-*` attribute or an exact accessible name, never a substring of
visible text: album-review 04's tick box "Pick An Exceptionally Long Title…" matched the phone
band check's loose Title lookup and broke it.
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from bears.config import MODULES
from bears.tests.smoke import (
    checks_app,
    checks_audio_editor,
    checks_discovery,
    checks_downloader,
    checks_importer,
    checks_library,
    fake_listenbrainz,
    scenario,
)
from bears.tests.smoke.browser import launch_chromium, playwright_mismatch
from bears.tests.smoke.harness import SmokeRun

REPO = Path(__file__).resolve().parents[4]
DIST = REPO / "frontend" / "dist"
STARTUP_TIMEOUT_S = 60
# Port 9 refuses at once: slskd unreachable, the way the Downloader has to cope with it.
FAKE_SLSKD_URL = checks_downloader.FAKE_SLSKD_URL


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _request(url: str, method: str = "GET", body: dict | None = None) -> bytes:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    request = urllib.request.Request(url, method=method, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=5) as resp:
        return resp.read()


def _start_server(
    work: Path,
    port: int,
    disabled_modules: str = "",
    server_module: str = "bears.tests.smoke.server",
    settings: dict[str, str] | None = None,
) -> subprocess.Popen:
    env = {
        **os.environ,
        "PYTHONPATH": str(REPO / "backend"),
        "BEARS_IMPORT_DIR": str(work / "import"),
        "BEARS_LIBRARY_DIR": str(work / "library"),
        "BEARS_DB_PATH": str(work / "bears.db"),
        # Every setting that could reach a real service is pinned; the server also runs from the
        # work dir so a developer's .env can't fill them in. Port 9 refuses at once, which the
        # importer already treats as a non-fatal failed rescan trigger.
        "BEARS_NAVIDROME_URL": "http://127.0.0.1:9",
        "BEARS_NAVIDROME_USERNAME": "smoke",
        "BEARS_NAVIDROME_PASSWORD": "smoke",
        "BEARS_ACOUSTID_USER_KEY": "",
        "BEARS_APP_CONTACT": "",
        "BEARS_DISCOGS_TOKEN": "",
        "BEARS_DOWNLOADS_DIR": str(work / "downloads"),
        "BEARS_SLSKD_URL": FAKE_SLSKD_URL,
        "BEARS_SLSKD_API_KEY": "",
        "BEARS_DISABLED_MODULES": disabled_modules,
        **(settings or {}),
    }
    log = (work / "server.log").open("w")
    return subprocess.Popen(
        [sys.executable, "-m", server_module, str(port)],
        cwd=work,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )


def _wait_until_matched(base_url: str, server: subprocess.Popen) -> None:
    """Up, and every Incoming track matched. Each rescan polls the import folder once; a file is
    picked up once its size is the same on two polls in a row."""
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("the app exited during startup")
        try:
            _request(f"{base_url}/api/importer/rescan", "POST")
            rows = json.loads(_request(f"{base_url}/api/importer/pending"))
            if len(rows) == len(scenario.INCOMING) and all(
                r["status"] == "needs_review" for r in rows
            ):
                return
        except OSError:
            pass  # not listening yet
        time.sleep(0.25)
    raise RuntimeError(f"the Incoming tracks weren't all matched within {STARTUP_TIMEOUT_S}s")


def _listen_on_listenbrainz(base_url: str) -> None:
    """Set the fake ListenBrainz user and wait until Discovery has stored its Playlists (the
    startup check ran with no username)."""
    _request(
        f"{base_url}/api/settings/discovery.listenbrainz_username",
        "PUT",
        {"value": fake_listenbrainz.USERNAME},
    )
    _request(f"{base_url}/api/discovery/refresh", "POST")
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        home = json.loads(_request(f"{base_url}/api/discovery/rows"))
        stored = sum(len(row["playlists"]) for row in home["rows"])
        if not home["checking"] and stored == len(fake_listenbrainz.SHOWN):
            return
        if not home["checking"] and home["notice"]:
            raise RuntimeError(f"the ListenBrainz check failed: {home['notice']}")
        time.sleep(0.25)
    raise RuntimeError(f"Discovery didn't store the fake Playlists within {STARTUP_TIMEOUT_S}s")


def _run_checks(run: SmokeRun, work: Path) -> None:
    library_dir = work / "library"
    with sync_playwright() as p:
        browser = launch_chromium(p)
        # Everything that leaves the import folder and library as they were, then the flows that
        # accept and reject for real.
        checks_app.check_pages(run, browser)
        checks_app.check_theme(run, browser)
        checks_app.check_theme_controls_agree(run, browser)
        checks_app.check_settings_failures(run, browser)
        checks_app.check_replaygain_setting(run, browser)
        checks_app.check_recently_handled_modal_closing(run, browser)
        checks_app.check_phone_band(run, browser)
        checks_downloader.check_settings_status(run, browser)
        checks_downloader.check_quality_range(run, browser)
        # Seeds a Ran-out request with Unverified downloads, and deletes it at the end.
        checks_downloader.check_unverified_preview(run, browser, work)
        checks_discovery.check_rows(run, browser)
        checks_discovery.check_edit_rows(run, browser)
        checks_discovery.check_playlist_page(run, browser)
        checks_discovery.check_preview(run, browser)
        checks_discovery.check_picks(run, browser)
        checks_discovery.check_empty_state(run, browser)
        checks_discovery.check_search(run, browser)
        checks_discovery.check_search_without_username(run, browser)
        # Leaves Search and Playlist tracks Requested: after every check that counts requests.
        checks_discovery.check_search_picks(run, browser)
        # Leaves the album page's "Ramp" tracks Requested.
        checks_discovery.check_search_album(run, browser)
        checks_discovery.check_search_artist(run, browser)
        # Last of the Discovery checks: it deletes Playlists.
        checks_discovery.check_delete(run, browser)
        checks_library.check_album_table(run, browser)
        checks_library.check_preview_player(run, browser)
        checks_library.check_track_modal(run, browser)
        checks_library.check_redownload(run, browser)
        checks_library.check_change_cover(run, browser)
        checks_library.check_find_release(run, browser)
        checks_library.check_link_all(run, browser)
        checks_library.check_edit_album(run, browser)
        checks_library.check_rename_artist(run, browser)
        checks_library.check_spelled_two_ways(run, browser)
        checks_library.check_move_to_album(run, browser)
        checks_library.check_gather(run, browser)
        checks_library.check_leftover_folders(run, browser)
        checks_audio_editor.check_open_track(run, browser)
        checks_audio_editor.check_listen(run, browser)
        checks_audio_editor.check_cut(run, browser)
        checks_audio_editor.check_fade(run, browser)
        checks_audio_editor.check_trim_silence(run, browser)
        checks_audio_editor.check_no_track(run, browser)
        # Saves a Trim and undoes it: the library ends as it started.
        checks_audio_editor.check_save(run, browser, library_dir)
        checks_importer.check_library_candidate(run, browser)
        checks_importer.check_states(run, browser)
        checks_importer.check_incoming_album(run, browser)
        # Groups two single tracks by hand, then breaks them up again.
        checks_importer.check_group_by_hand(run, browser)
        # Edits the album's tags and Tags it by hand, then puts it back.
        checks_importer.check_album_tag_edits(run, browser)
        checks_importer.check_flows(run, browser, library_dir)
        # Last: it takes the Incoming album out of the import folder.
        checks_importer.check_accept_album(run, browser)
        # After every other importer check: it adds an Incoming track they don't count.
        checks_importer.check_upload(run, browser)
        browser.close()


def _stop(server: subprocess.Popen) -> None:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()


def _check_every_module_disabled(run: SmokeRun) -> None:
    """A second app of its own, on empty folders, with every module in BEARS_DISABLED_MODULES
    (`checks_app.check_every_module_disabled`). Its log is printed here if a check failed: its
    folder is gone by the time the run reports."""
    failures_before = len(run.failures)
    with tempfile.TemporaryDirectory(prefix="bears-smoke-off-") as tmp:
        work = Path(tmp)
        for folder in ("import", "library", "downloads"):
            (work / folder).mkdir()
        port = _free_port()
        run.base_url = f"http://127.0.0.1:{port}"
        server = _start_server(work, port, disabled_modules=",".join(MODULES))
        try:
            _wait_until_up(run.base_url, server)
            with sync_playwright() as p:
                browser = launch_chromium(p)
                checks_app.check_every_module_disabled(run, browser)
                browser.close()
        except Exception as exc:
            run.fail(f"stopped: {exc}")
        finally:
            _stop(server)
        server_log = (work / "server.log").read_text().strip()
        if len(run.failures) > failures_before and server_log:
            print("\nsmoke: every-module-disabled app log (last 40 lines):")
            print("\n".join(server_log.splitlines()[-40:]))


def _wait_until_up(base_url: str, server: subprocess.Popen) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("the app exited during startup")
        try:
            _request(f"{base_url}/healthz")
            return
        except OSError:
            time.sleep(0.25)  # not listening yet
    raise RuntimeError(f"the app didn't start within {STARTUP_TIMEOUT_S}s")


def main() -> int:
    mismatch = playwright_mismatch()
    if mismatch:
        print(f"smoke: {mismatch}", file=sys.stderr)
        return 2
    if not (DIST / "index.html").is_file():
        print(
            f"smoke: no frontend build at {DIST}; run `pnpm build` in frontend/ first",
            file=sys.stderr,
        )
        return 2

    with tempfile.TemporaryDirectory(prefix="bears-smoke-") as tmp:
        work = Path(tmp)
        scenario.generate(work / "import", work / "library")
        (work / "downloads").mkdir()
        port = _free_port()
        base_url = f"http://127.0.0.1:{port}"
        run = SmokeRun(base_url)
        server = _start_server(work, port)
        try:
            _wait_until_matched(base_url, server)
            _listen_on_listenbrainz(base_url)
            _run_checks(run, work)
        except Exception as exc:
            run.fail(f"stopped: {exc}")
        finally:
            _stop(server)
        # Last: it points `run` at an app of its own.
        _check_every_module_disabled(run)

        if run.failures:
            print(f"\nsmoke: FAILED ({len(run.failures)} failure(s), {run.passed} checks passed)")
            for failure in run.failures:
                print(f"  ✗ {failure}")
            server_log = (work / "server.log").read_text().strip()
            if server_log:
                print("\nsmoke: app log (last 40 lines):")
                print("\n".join(server_log.splitlines()[-40:]))
            return 1
    print(f"smoke: OK ({run.passed} checks passed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
