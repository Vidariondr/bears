"""Library smoke checks: the album table shows the seeded library, an album expands to its
tracks, and search and the artist filter narrow the table. Read-only: nothing in the library
changes.
"""

from playwright.sync_api import Browser, expect

from bears.tests.smoke import scenario
from bears.tests.smoke.harness import SmokeRun


def check_album_table(run: SmokeRun, browser: Browser) -> None:
    with run.group("library album table"):
        for scheme in ("light", "dark"):
            for size, width, height in (("desktop", 1440, 900), ("phone", 390, 844)):
                pg = run.new_page(browser, width, height, scheme)
                tags = scenario.LIBRARY_TRACK.tags

                run.step(f"{scheme} {size}: the seeded album is listed with its cover")
                pg.goto(f"{run.base_url}/library")
                album = pg.get_by_role("button", name=tags.album)
                expect(album).to_be_visible()
                row = pg.locator("tr").filter(has=album)
                expect(row.get_by_role("img", name="cover art")).to_be_visible()
                coverless = pg.locator("tr").filter(
                    has=pg.get_by_role("button", name=scenario.COVERLESS_LIBRARY_TRACK.tags.album)
                )
                expect(coverless.get_by_role("img", name="No cover art")).to_be_visible()

                run.step(f"{scheme} {size}: the album expands to its tracks")
                album.click()
                expect(album).to_have_attribute("aria-expanded", "true")
                tracks = pg.get_by_role("table", name=f"Tracks of {tags.album}")
                expect(tracks.get_by_text(tags.title, exact=True)).to_be_visible()

                run.step(f"{scheme} {size}: search narrows the table")
                search = pg.get_by_label("Search the library")
                search.fill("no such album anywhere")
                expect(pg.get_by_text("No albums match.")).to_be_visible()
                search.fill(tags.title)
                expect(album).to_be_visible()
                search.fill("")

                run.step(f"{scheme} {size}: an artist filters the table")
                row.locator("button:visible", has_text=tags.artist).click()
                strip = pg.get_by_label("Artist", exact=True)
                expect(strip).to_contain_text(tags.artist)
                expect(strip).to_contain_text("1 album")
                strip.get_by_role("button", name="Show every artist").click()
                expect(strip).to_be_hidden()

                scroll_width = pg.evaluate("document.documentElement.scrollWidth")
                run.check(
                    scroll_width <= width,
                    f"horizontal page scroll ({scroll_width}px wide at {width}px)",
                    pg,
                )
                pg.context.close()
