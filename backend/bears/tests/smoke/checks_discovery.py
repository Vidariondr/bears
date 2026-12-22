"""Discovery smoke checks: the fake ListenBrainz's Playlists (`fake_listenbrainz.py`) as rows of
cards on the home, and the home without a username. None of them change the Library or the
import folder."""

import json

from playwright.sync_api import Browser, expect

from bears.tests.smoke import fake_listenbrainz
from bears.tests.smoke.harness import SmokeRun

SERIES_NAMES = {
    "weekly-exploration": "Weekly Exploration",
    "weekly-jams": "Weekly Jams",
    "daily-jams": "Daily Jams",
}


def check_rows(run: SmokeRun, browser: Browser) -> None:
    with run.group("discovery rows"):
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/discovery")

        run.step("one row per series, each with its Playlists, newest first")
        for series, name in SERIES_NAMES.items():
            row = pg.get_by_role("region", name=name)
            expect(row).to_be_visible()
            shown = [p for p in fake_listenbrainz.SHOWN if p.series == series]
            cards = row.get_by_role("link")
            expect(cards).to_have_count(len(shown))
            for card, playlist in zip(cards.all(), shown, strict=True):
                count = len(playlist.tracks)
                expect(card).to_contain_text(f"{count} {'track' if count == 1 else 'tracks'}")
                expect(card).to_contain_text("New")
        run.check(
            pg.locator("main a[href^='/discovery/playlists/']").count()
            == len(fake_listenbrainz.SHOWN),
            "the LB Radio playlist isn't shown",
            pg,
        )

        run.step("a card with four covers shows them, one with fewer the bear mark")
        exploration = pg.get_by_role("region", name="Weekly Exploration").get_by_role("link")
        mosaic = exploration.first.locator("img")
        expect(mosaic).to_have_count(4)
        for image in mosaic.all():
            image.scroll_into_view_if_needed()
            expect(image).to_have_js_property("complete", True)
            run.check(image.evaluate("img => img.naturalWidth") > 0, "the cover image loaded", pg)
        expect(exploration.nth(1).locator("img")).to_have_count(0)
        expect(exploration.nth(1).locator("svg")).to_have_count(1)

        run.step("Refresh checks again and stores nothing twice")
        pg.get_by_role("button", name="Refresh").click()
        expect(pg.get_by_role("button", name="Refresh")).to_be_enabled()
        expect(pg.locator("main a[href^='/discovery/playlists/']")).to_have_count(
            len(fake_listenbrainz.SHOWN)
        )
        pg.context.close()


def _row_names(pg) -> list[str]:
    return pg.locator("main section[aria-labelledby] h2").all_inner_texts()


def check_edit_rows(run: SmokeRun, browser: Browser) -> None:
    """Leaves the rows as it found them (default order, none hidden)."""
    with run.group("discovery edit rows"):
        pg = run.new_page(browser, 390, 844, "dark")
        pg.goto(f"{run.base_url}/discovery")
        expect(pg.get_by_role("region", name="Daily Jams")).to_be_visible()

        run.step("move Daily Jams to the top and hide Weekly Jams")
        pg.get_by_role("button", name="Edit rows").click()
        panel = pg.get_by_role("group", name="Edit rows")
        panel.get_by_role("button", name="Move Daily Jams up").click()
        expect(panel.get_by_role("button", name="Move Daily Jams up")).to_be_enabled()
        panel.get_by_role("button", name="Move Daily Jams up").click()
        expect(panel.get_by_role("button", name="Move Daily Jams up")).to_be_disabled()
        panel.get_by_role("button", name="Hide Weekly Jams").click()
        expect(pg.get_by_role("region", name="Weekly Jams")).to_have_count(0)
        panel.get_by_role("button", name="Done").click()
        expect(panel).to_have_count(0)

        run.step("after a reload, both stick")
        pg.reload()
        expect(pg.get_by_role("region", name="Daily Jams")).to_be_visible()
        run.check(
            _row_names(pg) == ["Daily Jams", "Weekly Exploration"],
            "Daily Jams first, Weekly Jams hidden",
            pg,
        )

        run.step("showing Weekly Jams again brings back its Playlists")
        pg.get_by_role("button", name="Edit rows").click()
        pg.get_by_role("button", name="Show Weekly Jams").click()
        weekly_jams = [p for p in fake_listenbrainz.SHOWN if p.series == "weekly-jams"]
        expect(pg.get_by_role("region", name="Weekly Jams").get_by_role("link")).to_have_count(
            len(weekly_jams)
        )
        # Showing it started a check: let it end before putting the order back.
        expect(pg.get_by_role("button", name="Refresh")).to_be_enabled()
        pg.request.put(
            f"{run.base_url}/api/discovery/rows",
            data={"order": list(SERIES_NAMES), "hidden": []},
        )
        pg.reload()
        expect(pg.get_by_role("region", name="Daily Jams")).to_be_visible()
        run.check(_row_names(pg) == list(SERIES_NAMES.values()), "the default order is back", pg)
        pg.context.close()


def check_empty_state(run: SmokeRun, browser: Browser) -> None:
    with run.group("discovery without a username"):
        pg = run.new_page(browser, 390, 844, "dark")
        home = pg.request.get(f"{run.base_url}/api/discovery/rows").json()
        empty = {**home, "username": "", "rows": [{**r, "playlists": []} for r in home["rows"]]}
        pg.route(
            "**/api/discovery/rows",
            lambda r: r.fulfill(content_type="application/json", body=json.dumps(empty)),
        )
        pg.goto(f"{run.base_url}/discovery")

        run.step("asks for the username and links to Settings")
        expect(
            pg.get_by_text("Add your ListenBrainz username to see your playlists")
        ).to_be_visible()
        expect(pg.get_by_text("Turn on ListenBrainz scrobbling in Navidrome")).to_be_visible()
        pg.get_by_role("link", name="Open Settings").click()
        expect(pg.locator("#listenbrainz-username")).to_be_visible()
        pg.context.close()
