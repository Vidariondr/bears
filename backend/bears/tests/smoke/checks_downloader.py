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
        # The first status is the connection; the YouTube cookies one comes later.
        status = pg.get_by_role("region", name="Downloader").get_by_role("status").first
        expect(status).not_to_have_text("Checking…")
        shown = status.inner_text().strip()
        expected = "Can't reach the Soulseek client."
        run.check(shown == expected, f"slskd status reads {shown!r}, not {expected!r}", pg)
        # The address and how to fix it are in its tooltip.
        tooltip = status.get_attribute("title") or ""
        run.check(SLSKD_URL in tooltip, f"slskd status tooltip reads {tooltip!r}", pg)
        section = pg.get_by_role("region", name="Downloader")
        warning = section.get_by_text("Downloads aren’t checked")
        run.check(warning.is_visible(), "no warning that downloads aren't checked", pg)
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
