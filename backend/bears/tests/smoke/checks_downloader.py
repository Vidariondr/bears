"""Downloader smoke checks, with slskd unreachable (the smoke server points it at port 9): the
Settings page's Downloader section says so in plain words, and (no AcoustID user key) warns that
downloads aren't checked; and the Downloader page plays the Unverified downloads of a request
seeded into its tables (the smoke server's downloader takes no requests of its own)."""

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from playwright.sync_api import Browser, expect

from bears.tests.smoke import scenario
from bears.tests.smoke.harness import SmokeRun

FAKE_SLSKD_URL = "http://127.0.0.1:9"

# The seeded request (Every source ran out; waits for Let through or Discard) and its files: two
# the browser can play, and an AIFF it can't.
SEEDED_ARTIST, SEEDED_TITLE = "Smoke Artist", "Unverified Song"
UNVERIFIED_FILES = ("01 - Unverified Song.mp3", "Unverified Song (live).mp3", "Unverified.aiff")


def _seed_unverified(work: Path) -> None:
    """A Ran-out request with `UNVERIFIED_FILES` waiting under Needs you, its files generated
    tones in the downloads folder. Its Download request is seeded too, still `requested` as a
    ran-out one stays: the downloader's supervisor finishes a request whose Download request
    is unknown as cancelled (`download_requests.is_cancelled`), with its files, within a round
    (#38)."""
    folder = work / "downloads" / "bears-smoke-1"
    folder.mkdir(parents=True)
    now = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")  # the tables keep naive UTC
    with sqlite3.connect(work / "bears.db") as db:
        # A Discovery request whose track is on no Playlist: no page shows it but the Downloader.
        db.execute(
            "INSERT INTO download_requests (id, match_key, status, created_at, updated_at)"
            " VALUES (900001, 'smoke seeded|unverified song', 'requested', ?, ?)",
            (now, now),
        )
        row = db.execute(
            "INSERT INTO downloader_requests (download_request_id, artist, title, origin, state,"
            " source_index, created_at, updated_at) VALUES (900001, ?, ?, 'discovery', 'ran-out',"
            " 1, ?, ?)",
            (SEEDED_ARTIST, SEEDED_TITLE, now, now),
        ).lastrowid
        for i, name in enumerate(UNVERIFIED_FILES):
            path = folder / name
            if path.suffix == ".mp3":
                scenario.make_track(scenario.Track(name, 440 + 110 * i), path)
            else:
                path.write_bytes(b"FORM")  # never played: only its name matters
            db.execute(
                "INSERT INTO downloader_unverified (request_id, path, file_name, quality, peer,"
                " reason, created_at) VALUES (?, ?, ?, 'MP3 320', 'smokepeer', 'unknown', ?)",
                (row, str(path), name, now),
            )


def _unseed_unverified(work: Path) -> None:
    """Puts the fakes back: deletes what `_seed_unverified` added (the request, its rows and its
    folder), so the request no longer waits under Needs you."""
    with sqlite3.connect(work / "bears.db") as db:
        ids = "SELECT id FROM downloader_requests WHERE download_request_id = 900001"
        db.execute(f"DELETE FROM downloader_unverified WHERE request_id IN ({ids})")
        db.execute(f"DELETE FROM downloader_attempts WHERE request_id IN ({ids})")
        db.execute("DELETE FROM downloader_requests WHERE download_request_id = 900001")
        db.execute("DELETE FROM download_requests WHERE id = 900001")
    shutil.rmtree(work / "downloads" / "bears-smoke-1", ignore_errors=True)


def check_settings_status(run: SmokeRun, browser: Browser) -> None:
    with run.group("downloader settings status"):
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/settings")
        # The first status is the connection; the YouTube cookies one comes later.
        status = pg.get_by_role("region", name="Downloader").get_by_role("status").first
        expect(status).not_to_have_text("Checking…")
        shown = status.inner_text().strip()
        expected = "Can't reach the Soulseek client."
        run.check(shown == expected, f"slskd status reads {shown!r}, not {expected!r}", pg)
        # The address and how to fix it are in its tooltip.
        tooltip = status.get_attribute("title") or ""
        run.check(FAKE_SLSKD_URL in tooltip, f"slskd status tooltip reads {tooltip!r}", pg)
        section = pg.get_by_role("region", name="Downloader")
        warning = section.get_by_text("Song recognition isn't set up")
        run.check(warning.is_visible(), "no warning that downloads aren't checked", pg)
        # The service and its setting are in its tooltip, not the text.
        tooltip = warning.get_attribute("title") or ""
        named = "BEARS_ACOUSTID_USER_KEY" in tooltip
        run.check(named, f"unchecked-downloads tooltip reads {tooltip!r}", pg)
        cookies = section.get_by_text("No cookies file.")
        expect(cookies).to_be_visible()
        pg.context.close()


def check_quality_range(run: SmokeRun, browser: Browser) -> None:
    """The Soulseek quality range: a floor above the ceiling is flagged and can't be saved, a
    good one is saved and kept. Puts the defaults back at the end."""
    with run.group("downloader quality range"):
        pg = run.new_page(browser, 390, 844, "dark")
        pg.goto(f"{run.base_url}/settings")
        section = pg.get_by_role("region", name="Downloader")
        save = section.get_by_role("button", name="Save downloader settings")
        lowest = section.get_by_label("Lowest")
        expect(lowest).to_have_value("mp3-v0")
        expect(section.get_by_label("Best")).to_have_value("flac-16")

        lowest.select_option("flac-24")
        expect(section.get_by_role("alert")).to_have_text(
            "The lowest quality can't be better than the highest quality."
        )
        expect(save).to_be_disabled()

        lowest.select_option("mp3-320")
        expect(section.get_by_role("alert")).to_have_count(0)
        save.click()
        expect(section.get_by_role("status").filter(has_text="Saved")).to_be_visible()

        pg.reload()
        section = pg.get_by_role("region", name="Downloader")
        lowest = section.get_by_label("Lowest")
        expect(lowest).to_have_value("mp3-320")
        run.check(pg.evaluate("document.documentElement.scrollWidth <= innerWidth"),
                  "the Settings page scrolls sideways at phone width", pg)  # fmt: skip

        lowest.select_option("mp3-v0")
        section.get_by_role("button", name="Save downloader settings").click()
        expect(section.get_by_role("status").filter(has_text="Saved")).to_be_visible()
        pg.context.close()


def check_unverified_preview(run: SmokeRun, browser: Browser, work: Path) -> None:
    """Needs you's ▶ plays an Unverified download in the page's one player, switches to another,
    and Discard on the playing one closes it. Seeds its own request and deletes it at the end."""
    with run.group("downloader unverified preview"):
        _seed_unverified(work)
        first, second, aiff = UNVERIFIED_FILES
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/downloader")
        player = pg.get_by_role("region", name="Preview player")
        playing = (
            "(n) => { const a = [...document.querySelectorAll('audio')];"
            " return a.length === 1 && a[0].src.includes(`/unverified/`) && a[0].currentTime > 0"
            " && document.querySelector('[aria-label=\"Preview player\"]')"
            ".textContent.includes(n) }"
        )

        run.step("▶ plays the file in one player, with the request's artist and title")
        pg.get_by_role("button", name=f"Play {first}", exact=True).click()
        expect(player).to_contain_text(first)
        expect(player).to_contain_text(f"{SEEDED_ARTIST} – {SEEDED_TITLE}")
        pg.wait_for_function(playing, arg=first)
        expect(pg.get_by_role("button", name=f"Play {first}", exact=True)).to_have_attribute(
            "aria-pressed", "true"
        )

        run.step("another row's ▶ switches the player to its file")
        pg.get_by_role("button", name=f"Play {second}", exact=True).click()
        expect(player).to_contain_text(second)
        pg.wait_for_function(playing, arg=second)
        expect(pg.get_by_role("button", name=f"Play {first}", exact=True)).to_have_attribute(
            "aria-pressed", "false"
        )

        run.step("a file the browser can't play has its ▶ disabled")
        expect(pg.get_by_role("button", name="Your browser can't play AIFF")).to_be_disabled()

        run.step("Discard on the playing file closes the player")
        pg.get_by_role("button", name=f"Discard {second}", exact=True).click()
        expect(player).to_be_hidden()
        expect(pg.get_by_role("button", name=f"Play {second}", exact=True)).to_have_count(0)
        run.check(pg.evaluate("document.querySelectorAll('audio').length") == 0,
                  "an audio player is left after Discard", pg)  # fmt: skip
        pg.context.close()
        _unseed_unverified(work)
