"""Audio editor smoke checks: a Library track opens in the editor from its track modal (closing
the Library's floating player), with its header and the whole-track waveform redrawn in the
other theme; Play/Pause plays it through the editor's one player, the playhead moves and a click
on the waveform seeks; the page without a track, and with an unknown one, points back to the
Library. Nothing here changes the library.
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
            sources = pg.evaluate("[...document.querySelectorAll('audio')].map(a => a.src)")
            run.check(
                len(sources) == 1 and sources[0].endswith("/audio"),
                f"the Library's player closed and the editor's is the only one ({sources})",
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


# The alpha of the waveform's top row at a fraction across it: only the playhead reaches there.
_TOP_ALPHA = """
([c, f]) => {
  const g = c.getContext('2d')
  const x = Math.min(c.width - 1, Math.floor(c.width * f))
  return g.getImageData(x, 1, 1, 1).data[3]
}
"""


def _open_in_editor(run: SmokeRun, pg: Page) -> None:
    tags = scenario.LIBRARY_TRACK.tags
    pg.goto(f"{run.base_url}/library")
    pg.get_by_role("button", name=tags.album).click()
    tracks = pg.get_by_role("table", name=f"Tracks of {tags.album}")
    tracks.get_by_role("button", name=tags.title, exact=True).click()
    pg.get_by_role("dialog", name=tags.title).get_by_role(
        "link", name="Send to audio editor"
    ).click()
    expect(pg.locator("main h1")).to_have_text(tags.title)


def check_listen(run: SmokeRun, browser: Browser) -> None:
    with run.group("audio editor: listen to the track"):
        pg = run.new_page(browser, 1440, 900, "light")
        _open_in_editor(run, pg)
        waveform = pg.get_by_role("img", name="Waveform of the whole track")
        pg.wait_for_function("document.querySelector('main canvas')?.width > 0")
        readout = pg.locator("main").get_by_text(re.compile(r"^\d+:\d\d\.\d\d / \d+:\d\d$"))

        run.step("the time shows next to Play, from the start")
        expect(readout).to_have_text("0:00.00 / 0:06")

        run.step("Play plays it through the editor's one player, and the playhead moves")
        pg.get_by_role("button", name="Play", exact=True).click()
        expect(pg.get_by_role("button", name="Pause", exact=True)).to_be_visible()
        pg.wait_for_function("document.querySelector('audio').currentTime > 0.3")
        expect(readout).not_to_have_text("0:00.00 / 0:06")
        run.check(
            pg.evaluate("document.querySelectorAll('audio').length") == 1,
            "one audio player while playing",
            pg,
        )

        run.step("a click on the waveform while playing seeks, and playing goes on")
        box = waveform.bounding_box()
        assert box is not None
        waveform.click(position={"x": box["width"] / 2, "y": box["height"] / 2})
        pg.wait_for_function(
            "(() => { const a = document.querySelector('audio');"
            " return !a.paused && a.currentTime >= 3 && a.currentTime < 5 })()"
        )

        run.step("Pause stops it; a click while paused moves the playhead there")
        pg.get_by_role("button", name="Pause", exact=True).click()
        expect(pg.get_by_role("button", name="Play", exact=True)).to_be_visible()
        waveform.click(position={"x": box["width"] * 0.25, "y": box["height"] / 2})
        expect(readout).to_have_text(re.compile(r"^0:01\.[45]\d / 0:06$"))
        run.check(
            pg.evaluate("document.querySelector('audio').paused"), "still paused after a seek", pg
        )
        pg.wait_for_function(f"({_TOP_ALPHA})([document.querySelector('main canvas'), 0.25]) > 0")
        run.check(
            waveform.evaluate(f"c => ({_TOP_ALPHA})([c, 0.75])") == 0,
            "the playhead is drawn only where it is",
            pg,
        )
        pg.context.close()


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
