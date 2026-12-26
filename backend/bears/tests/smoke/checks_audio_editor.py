"""Audio editor smoke checks: a Library track opens in the editor from its track modal (closing
the Library's floating player), with its header and the whole-track waveform redrawn in the
other theme; Play/Pause plays it through the editor's one player, the playhead moves and a click
on the waveform seeks; the cut is set by typing, nudging and dragging in a close-up, heard live,
reset, and leaving with it unsaved asks first; the fades are typed, nudged and dragged by their
knobs, always fitting what's kept; the page without a track, and with an unknown one, points
back to the Library. Saving a Trim (of the seeded FLAC) shows the "Trimmed" notice and reloads
on the new length; its Undo puts the original bytes back, so the library ends as it started.
"""

import re
from pathlib import Path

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
            # A canvas is 300 px wide before it is sized and drawn, so wait for the drawing itself.
            pg.wait_for_function(
                "(() => { const c = document.querySelector('main canvas');"
                f" return c && !({_CENTRE_PIXEL})(c).endsWith(',0') }})()",
                timeout=5000,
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


# The most opaque pixel of the waveform's middle row within 3 px of a fraction across it. The
# waveform (drawn at 0.8 alpha) and the close-up boxes' light fill never reach full opacity
# there; only the playhead does.
_MID_ALPHA = """
([c, f]) => {
  const g = c.getContext('2d')
  const x = Math.max(0, Math.min(c.width - 7, Math.floor(c.width * f) - 3))
  const d = g.getImageData(x, Math.floor(c.height / 2), 7, 1).data
  let most = 0
  for (let i = 3; i < d.length; i += 4) most = Math.max(most, d[i])
  return most
}
"""
_PLAYHEAD_AT_QUARTER = (
    f"(c) => ({_MID_ALPHA})([c, 0.25]) === 255 && ({_MID_ALPHA})([c, 0.75]) < 255"
)


def _open_in_editor(
    run: SmokeRun, pg: Page, track: scenario.Track = scenario.LIBRARY_TRACK
) -> None:
    tags = track.tags
    assert tags is not None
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
        pg.wait_for_function(f"({_PLAYHEAD_AT_QUARTER})(document.querySelector('main canvas'))")
        pg.context.close()


def check_cut(run: SmokeRun, browser: Browser) -> None:
    with run.group("audio editor: cut the start and end"):
        pg = run.new_page(browser, 1440, 900, "light")
        _open_in_editor(run, pg)
        main = pg.locator("main")
        start = main.get_by_role("textbox", name="Start", exact=True)
        end = main.get_by_role("textbox", name="End", exact=True)
        footer = main.get_by_text(re.compile(r"^\d+:\d\d\.\d\d → \d+:\d\d\.\d\d$"))
        pg.wait_for_function("document.querySelectorAll('main canvas').length === 3")

        run.step("it opens on the whole track, with nothing to reset")
        expect(start).to_have_value("0:00.00")
        length = end.input_value()
        expect(footer).to_have_text(f"{length} → {length}")
        expect(main.get_by_role("button", name="Reset")).to_have_count(0)
        expect(main.get_by_role("link", name="Back to the Library")).to_be_visible()

        run.step("a typed start cuts it, and the footer and Back link say so")
        start.fill("0:01.50")
        start.press("Enter")
        expect(start).to_have_value("0:01.50")
        expect(footer).to_contain_text(f"{length} → ")
        expect(footer).not_to_have_text(f"{length} → {length}")
        expect(main.get_by_role("link", name="Back (discard changes)")).to_be_visible()

        run.step("the end stops 1 s after the start, typed or nudged, without an error")
        end.fill("0:02")
        end.press("Enter")
        expect(end).to_have_value("0:02.50")
        main.get_by_role("button", name="End −0.1 s").click()
        expect(end).to_have_value("0:02.50")
        expect(footer).to_have_text(f"{length} → 0:01.00")
        main.get_by_role("button", name="End +0.1 s").click()
        expect(end).to_have_value("0:02.60")
        run.check(main.get_by_role("alert").count() == 0, "no error shown at the limits", pg)

        run.step("Play plays from the new start and stops at the new end")
        pg.get_by_role("button", name="Play", exact=True).click()
        pg.wait_for_function(
            "(() => { const a = document.querySelector('audio');"
            " return !a.paused && a.currentTime > 1.5 && a.currentTime < 2.5 })()"
        )
        pg.wait_for_function("document.querySelector('audio').paused", timeout=5000)
        expect(pg.get_by_role("button", name="Play", exact=True)).to_be_visible()
        stopped = pg.evaluate("document.querySelector('audio').currentTime")
        run.check(2.5 <= stopped <= 2.9, f"stopped at the new end ({stopped:.2f} s)", pg)

        run.step("the start line drags in its close-up, stopping at the close-up's edge")
        closeup = main.get_by_role("img", name="Close-up of the start")
        box = closeup.bounding_box()
        assert box is not None
        y = box["y"] + box["height"] / 2
        pg.mouse.move(box["x"] + box["width"] * 1.5 / 6.1, y)
        pg.mouse.down()
        pg.mouse.move(box["x"] + box["width"] * 0.5, y, steps=4)
        pg.mouse.move(box["x"] - 40, y, steps=4)
        pg.mouse.up()
        expect(start).to_have_value("0:00.00")

        run.step("leaving asks first, in a dialog; Keep editing stays")
        nav = pg.get_by_role("navigation", name="Modules")
        library_link = nav.get_by_role("link", name="Library")
        library_link.click()
        dialog = pg.get_by_role("dialog", name="Discard your changes?")
        expect(dialog).to_be_visible()
        run.check(dialog.evaluate("d => d.matches(':modal')"), "the question is a modal dialog", pg)
        run.check(
            main.get_by_role("alert").filter(has_text="Discard your changes?").count() == 0,
            "no inline Discard your changes? row",
            pg,
        )
        expect(dialog.get_by_role("button", name="Keep editing")).to_be_focused()
        dialog.get_by_role("button", name="Keep editing").click()
        expect(dialog).to_be_hidden()
        expect(pg).to_have_url(re.compile(r"/audio-editor\?track=\d+$"))
        expect(start).to_have_value("0:00.00")

        run.step("Esc on the dialog keeps editing")
        library_link.click()
        expect(dialog).to_be_visible()
        pg.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(pg).to_have_url(re.compile(r"/audio-editor\?track=\d+$"))
        expect(start).to_have_value("0:00.00")

        run.step("Reset puts back the whole track, and then leaving doesn't ask")
        main.get_by_role("button", name="Reset").click()
        expect(end).to_have_value(length)
        expect(footer).to_have_text(f"{length} → {length}")
        main.get_by_role("link", name="Back to the Library").click()
        expect(pg).to_have_url(re.compile(r"/library$"))

        run.step("Discard in the dialog leaves with the changes")
        _open_in_editor(run, pg)
        start.fill("1")
        start.press("Enter")
        expect(main.get_by_role("link", name="Back (discard changes)")).to_be_visible()
        library_link.click()
        dialog.get_by_role("button", name="Discard").click()
        expect(pg).to_have_url(re.compile(r"/library$"))
        pg.context.close()


def _seconds(time: str) -> float:
    minutes, seconds = time.split(":")
    return int(minutes) * 60 + float(seconds)


def check_fade(run: SmokeRun, browser: Browser) -> None:
    with run.group("audio editor: fade in and out"):
        pg = run.new_page(browser, 1440, 900, "light")
        _open_in_editor(run, pg)
        main = pg.locator("main")
        start = main.get_by_role("textbox", name="Start", exact=True)
        end = main.get_by_role("textbox", name="End", exact=True)
        fade_in = main.get_by_role("textbox", name="Fade in", exact=True)
        fade_out = main.get_by_role("textbox", name="Fade out", exact=True)
        pg.wait_for_function("document.querySelectorAll('main canvas').length === 3")
        length = _seconds(end.input_value())

        run.step("each panel has a fade, none to begin with")
        expect(fade_in).to_have_value("0.0 s")
        expect(fade_out).to_have_value("0.0 s")

        run.step("the fades fit in what's kept, typed or nudged, without an error")
        for field, value in ((start, "1"), (end, "4")):
            field.fill(value)
            field.press("Enter")
        fade_in.fill("2")
        fade_in.press("Enter")
        expect(fade_in).to_have_value("2.0 s")
        fade_out.fill("5 s")
        fade_out.press("Enter")
        expect(fade_out).to_have_value("1.0 s")
        main.get_by_role("button", name="Fade out +0.1 s").click()
        main.get_by_role("button", name="Fade in +0.1 s").click()
        expect(fade_out).to_have_value("1.0 s")
        expect(fade_in).to_have_value("2.0 s")
        main.get_by_role("button", name="Fade in −0.1 s").click()
        expect(fade_in).to_have_value("1.9 s")
        run.check(main.get_by_role("alert").count() == 0, "no error shown at the limits", pg)

        run.step("the fade-in knob drags, and stops where the fade out begins")
        closeup = main.get_by_role("img", name="Close-up of the start")
        box = closeup.bounding_box()
        assert box is not None
        # The close-up of a short track shows all of it; the knob sits on the curve's top.
        left, width, y = box["x"], box["width"], box["y"] + 11

        def x_of(t: float) -> float:
            return left + width * t / length

        pg.mouse.move(x_of(2.9), y)
        pg.mouse.down()
        pg.mouse.move(x_of(2.2), y, steps=4)
        pg.mouse.move(x_of(1.5), y, steps=4)
        pg.mouse.up()
        expect(fade_in).to_have_value("0.5 s")
        pg.mouse.move(x_of(1.5), y)
        pg.mouse.down()
        pg.mouse.move(left + width + 40, y, steps=6)
        pg.mouse.up()
        expect(fade_in).to_have_value("2.0 s")

        run.step("Reset takes the fades away too")
        main.get_by_role("button", name="Reset").click()
        expect(fade_in).to_have_value("0.0 s")
        expect(fade_out).to_have_value("0.0 s")
        main.get_by_role("link", name="Back to the Library").click()
        expect(pg).to_have_url(re.compile(r"/library$"))
        pg.context.close()


def check_trim_silence(run: SmokeRun, browser: Browser) -> None:
    """The seeded tone has no silence, so Trim silence suggests the whole track. Saves nothing."""
    with run.group("audio editor: trim silence"):
        pg = run.new_page(browser, 1440, 900, "light")
        _open_in_editor(run, pg)
        main = pg.locator("main")
        start = main.get_by_role("textbox", name="Start", exact=True)
        end = main.get_by_role("textbox", name="End", exact=True)
        length = end.input_value()

        run.step("on a track without silence it suggests the whole track, and says so")
        start.fill("0:01.50")
        start.press("Enter")
        expect(main.get_by_role("button", name="Reset")).to_be_visible()
        main.get_by_role("button", name="Trim silence").click()
        # Only this note: Save's "Trimmed" notice is a status too, and can show beside it.
        no_silence = main.get_by_role("status").filter(has_text="No silence at either end.")
        expect(no_silence).to_be_visible()
        expect(start).to_have_value("0:00.00")
        expect(end).to_have_value(length)
        expect(main.get_by_role("button", name="Reset")).to_have_count(0)

        run.step("the note goes once the cut changes")
        main.get_by_role("button", name="Start +0.1 s").click()
        expect(no_silence).to_have_count(0)
        main.get_by_role("button", name="Reset").click()
        main.get_by_role("link", name="Back to the Library").click()
        expect(pg).to_have_url(re.compile(r"/library$"))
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


def check_save(run: SmokeRun, browser: Browser, library_dir: Path) -> None:
    """Saves a Trim of the seeded FLAC, then undoes it from the notice: the file is back to its
    original bytes, so the library ends as it started."""
    track = scenario.TRIM_TRACK
    path = library_dir / track.filename
    original = path.read_bytes()
    with run.group("audio editor: save a Trim, then undo it"):
        pg = run.new_page(browser, 1440, 900, "light")
        _open_in_editor(run, pg, track)
        main = pg.locator("main")
        start = main.get_by_role("textbox", name="Start", exact=True)
        end = main.get_by_role("textbox", name="End", exact=True)
        save = main.get_by_role("button", name="Save", exact=True)
        readout = main.get_by_text(re.compile(r"^\d+:\d\d\.\d\d / \d+:\d\d$"))
        pg.wait_for_function("document.querySelectorAll('main canvas').length === 3")

        run.step("Save is disabled until the cut changes")
        expect(save).to_be_disabled()
        start.fill("0:01.00")
        start.press("Enter")
        end.fill("0:05.00")
        end.press("Enter")
        expect(save).to_be_enabled()

        run.step("Save trims it: the notice, the new length, the cut back to the whole track")
        save.click()
        notice = main.get_by_role("status")
        expect(notice).to_contain_text("Trimmed: now 0:04 long", timeout=30_000)
        expect(readout).to_have_text("0:00.00 / 0:04")
        expect(start).to_have_value("0:00.00")
        expect(end).to_have_value("0:04.00")
        expect(save).to_be_disabled()
        expect(main.get_by_role("link", name="Back to the Library").first).to_be_visible()
        run.check(path.read_bytes() != original, "the file was trimmed in place", pg)
        run.check(
            pg.evaluate("document.querySelectorAll('audio').length") == 1,
            "still one audio player",
            pg,
        )
        pg.wait_for_function("document.querySelector('main canvas')?.width > 0")

        run.step("With unsaved changes, the notice's Undo asks to discard them first")
        start.fill("0:01.00")
        start.press("Enter")
        expect(notice.get_by_role("link", name="Back (discard changes)")).to_be_visible()
        notice.get_by_role("button", name="Undo").click()
        dialog = pg.get_by_role("dialog", name="Discard your changes?")
        expect(dialog).to_be_visible()
        expect(dialog).to_contain_text("undone")
        run.check(dialog.evaluate("d => d.matches(':modal')"), "the question is a modal dialog", pg)
        run.check(
            notice.get_by_text("Discard your changes?").count() == 0,
            "no inline Discard your changes? row in the notice",
            pg,
        )
        dialog.get_by_role("button", name="Keep editing").click()
        expect(dialog).to_be_hidden()
        expect(start).to_have_value("0:01.00")

        run.step("Undo in the notice, changes discarded, puts the original back")
        notice.get_by_role("button", name="Undo").click()
        dialog.get_by_role("button", name="Discard").click()
        expect(notice).to_contain_text("Trim undone.")
        expect(start).to_have_value("0:00.00")
        expect(readout).to_have_text("0:00.00 / 0:06")
        run.check(path.read_bytes() == original, "the original bytes are back", pg)
        pg.context.close()
