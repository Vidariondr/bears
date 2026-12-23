"""Audio editor smoke checks: a Library track opens in the editor from its track modal (closing
the Library's floating player), with its header and the whole-track waveform redrawn in the
other theme; the page without a track, and with an unknown one, points back to the Library.
Nothing here changes the library.
"""

import re

from playwright.sync_api import Browser, Page, expect

from bears.tests.smoke import scenario
from bears.tests.smoke.harness import SmokeRun

# The colour of the middle of the canvas, where the seeded tone's waveform is drawn.
_CENTRE_PIXEL = """
(c) => {
  const g = c.getContext('2d')
  const d = g.getImageData(Math.floor(c.width / 2), Math.floor(c.height / 2), 1, 1).data
  return Array.from(d).join(',')
}
"""


def _centre(pg: Page) -> str:
    return pg.get_by_role("img", name="Waveform of the whole track").evaluate(_CENTRE_PIXEL)


def check_open_track(run: SmokeRun, browser: Browser) -> None:
    with run.group("audio editor: open a Library track"):
        for size, width, height in (("desktop", 1440, 900), ("phone", 390, 844)):
            pg = run.new_page(browser, width, height, "light")
            tags = scenario.LIBRARY_TRACK.tags
            tracks = pg.get_by_role("table", name=f"Tracks of {tags.album}")

            run.step(f"{size}: the track modal's Send to audio editor opens the editor")
            pg.goto(f"{run.base_url}/library")
            pg.get_by_role("button", name=tags.album).click()
            pg.get_by_role("button", name=f"Play {tags.title}").click()
            pg.wait_for_function("document.querySelector('audio')?.currentTime > 0")
            tracks.get_by_role("button", name=tags.title, exact=True).click()
            modal = pg.get_by_role("dialog", name=tags.title)
            modal.get_by_role("link", name="Send to audio editor").click()
            expect(pg).to_have_url(re.compile(r"/audio-editor\?track=\d+$"))

            run.step(f"{size}: the header names the track, and the floating player is gone")
            expect(pg.locator("main h1")).to_have_text(tags.title)
            expect(pg.locator("main")).to_contain_text(tags.artist)
            expect(pg.locator("main")).to_contain_text(re.compile(r"MP3 · \d+ kbps"))
            expect(pg.get_by_role("region", name="Preview player")).to_be_hidden()
            run.check(
                pg.evaluate("document.querySelectorAll('audio').length") == 0,
                "the Library's player closed",
                pg,
            )

            run.step(f"{size}: the whole-track waveform is drawn, and redrawn in dark")
            expect(pg.get_by_role("img", name="Waveform of the whole track")).to_be_visible()
            pg.wait_for_function(
                "(() => { const c = document.querySelector('main canvas');"
                " return c && c.width > 0 })()"
            )
            light = _centre(pg)
            run.check(light.split(",")[3] != "0", "the waveform is drawn", pg)
            pg.locator("[aria-label=Theme]:visible").get_by_role(
                "button", name="Dark", exact=True
            ).click()
            pg.wait_for_function(
                f"document.querySelector('main canvas') && (() => {{"
                f" const c = document.querySelector('main canvas');"
                f" return ({_CENTRE_PIXEL})(c) !== {light!r} }})()"
            )

            scroll_width = pg.evaluate("document.documentElement.scrollWidth")
            run.check(
                scroll_width <= width,
                f"horizontal page scroll ({scroll_width}px wide at {width}px)",
                pg,
            )
            pg.context.close()  # the theme choice lives in this context's storage only


def check_no_track(run: SmokeRun, browser: Browser) -> None:
    with run.group("audio editor: no track, an unknown track"):
        pg = run.new_page(browser, 1440, 900, "light")

        run.step("without a track it points to the Library")
        pg.goto(f"{run.base_url}/audio-editor")
        expect(pg.locator("main")).to_contain_text("open it in the Library")
        back = pg.get_by_role("link", name="Back to the Library")
        expect(back).to_have_attribute("href", "/library")

        run.step("an unknown track says so, with the link")
        with run.expect_http_errors(404):
            pg.goto(f"{run.base_url}/audio-editor?track=999999")
            expect(pg.get_by_role("alert")).to_contain_text("isn't in the Library")
        expect(pg.get_by_role("link", name="Back to the Library")).to_be_visible()
        expect(pg.get_by_role("img", name="Waveform of the whole track")).to_have_count(0)
        pg.context.close()
