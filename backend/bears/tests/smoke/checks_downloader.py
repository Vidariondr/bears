"""Downloader smoke checks, with slskd unreachable (the smoke server points it at port 9): the
Settings page's Downloader section says so in plain words, and (no AcoustID key) warns that
downloads aren't checked."""

from playwright.sync_api import Browser, expect

from bears.tests.smoke.harness import SmokeRun

SLSKD_URL = "http://127.0.0.1:9"


def check_settings_status(run: SmokeRun, browser: Browser) -> None:
    with run.group("downloader settings status"):
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/settings")
        status = pg.get_by_role("region", name="Downloader").get_by_role("status")
        expect(status).not_to_have_text("Checking…")
        shown = status.inner_text().strip()
        expected = f"slskd isn't reachable at {SLSKD_URL}."
        run.check(shown == expected, f"slskd status reads {shown!r}, not {expected!r}", pg)
        section = pg.get_by_role("region", name="Downloader")
        warning = section.get_by_text("Downloads aren’t checked")
        run.check(warning.is_visible(), "no warning that downloads aren't checked", pg)
        pg.context.close()
