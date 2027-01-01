"""App-wide smoke checks: every page at desktop and phone width in both themes, the theme
controls, Settings' failure handling and the ReplayGain setting. None of them change the library
or the import folder.
"""

import json

from playwright.sync_api import Browser, Page, Route, expect

from bears.tests.smoke import scenario
from bears.tests.smoke.harness import SmokeRun
from bears.tests.smoke.importer_page import ImporterPage

PAGES = ("importer", "settings", "discovery", "downloader", "library", "audio-editor")
SIZES = (("desktop", 1440, 900), ("phone", 390, 844))
SAVE_FAILURE = "Unknown field {albm} in the layout template"


def _background(pg: Page) -> str:
    return pg.evaluate("getComputedStyle(document.body).backgroundColor")


def _pressed(pg: Page) -> str | None:
    """The choice the visible theme control shows as selected."""
    loc = pg.locator("[aria-label=Theme]:visible [aria-pressed=true]")
    return loc.text_content().strip() if loc.count() == 1 else None


def _pressed_everywhere(pg: Page) -> list[str]:
    """The choice every mounted theme control (side rail and phone top bar) shows as selected."""
    return pg.evaluate(
        "[...document.querySelectorAll('[aria-label=Theme]')]"
        ".map(g => g.querySelector('[aria-pressed=true]').textContent.trim())"
    )


def _choose_theme(pg: Page, name: str) -> None:
    pg.locator("[aria-label=Theme]:visible").get_by_role("button", name=name, exact=True).click()


def check_pages(run: SmokeRun, browser: Browser) -> None:
    with run.group("pages"):
        for scheme in ("light", "dark"):
            for size, width, height in SIZES:
                pg = run.new_page(browser, width, height, scheme)
                for page in PAGES:
                    run.step(f"{scheme} {size}")
                    pg.goto(f"{run.base_url}/{page}")
                    expect(pg.locator("main h1").first).to_be_visible()
                    if page == "importer":
                        # The longest names in the scenario are the likeliest to push the page wide.
                        importer = ImporterPage(pg)
                        importer.select(scenario.LONG_NAMES)
                        _check_long_values(run, importer, phone=size == "phone")
                    scroll_width = pg.evaluate("document.documentElement.scrollWidth")
                    run.check(
                        scroll_width <= width,
                        f"horizontal page scroll ({scroll_width}px wide at {width}px)",
                        pg,
                    )
                pg.context.close()


def _check_long_values(run: SmokeRun, importer: ImporterPage, *, phone: bool) -> None:
    """Long values show in full: the list row on hover, the tag comparison wrapped (stacked per
    field on a phone), a value with no spaces broken inside the word."""
    pg = importer.pg
    row_title = importer.row(scenario.LONG_TITLE).get_by_text(scenario.LONG_TITLE, exact=True)
    expect(row_title).to_have_attribute("title", scenario.LONG_TITLE)
    candidate = importer.candidates.first
    expect(candidate.locator("[data-candidate-title]")).to_have_attribute(
        "title", scenario.LONG_TITLE
    )
    expect(candidate.locator("[data-artist-credit]")).to_have_text(scenario.LONG_ARTIST)
    for field, value in (
        ("Title", scenario.LONG_TITLE),
        ("Artist", scenario.LONG_ARTIST),
        ("Album", scenario.LONG_UNBROKEN),
    ):
        current = importer.tag_value(field, "current")
        proposed = importer.tag_value(field, "proposed")
        for side, cell in (("Current", current), ("Proposed", proposed)):
            expect(cell).to_contain_text(value)
            clipped = cell.evaluate("el => el.scrollWidth > el.clientWidth")
            run.check(not clipped, f"{field} {side} shows its whole value", pg)
        c, p = current.bounding_box(), proposed.bounding_box()
        if phone:
            run.check(p["y"] >= c["y"] + c["height"] - 1, f"{field} Proposed is under Current", pg)
        else:
            run.check(abs(p["y"] - c["y"]) < 1, f"{field} Proposed is beside Current", pg)
    table = importer.tag_changes.bounding_box()
    panel = importer.tag_panel.bounding_box()
    run.check(
        table["x"] + table["width"] <= panel["x"] + panel["width"] + 1,
        "the tag comparison stays inside its panel",
        pg,
    )


def check_theme(run: SmokeRun, browser: Browser) -> None:
    with run.group("theme"):
        run.step("reference colors")
        pg = run.new_page(browser, 1440, 900, "light")
        pg.goto(f"{run.base_url}/settings")
        expect(pg.locator("main h1")).to_be_visible()
        light = _background(pg)
        pg.emulate_media(color_scheme="dark")
        dark = _background(pg)
        run.check(light != dark, f"light and dark backgrounds differ ({light} vs {dark})", pg)

        run.step("defaults to System, which follows the OS")
        run.check(_pressed(pg) == "System", f"default choice is System, not {_pressed(pg)}", pg)
        run.check(_background(pg) == dark, "System + OS dark shows dark", pg)
        pg.emulate_media(color_scheme="light")
        run.check(_background(pg) == light, "System follows the OS switching to light", pg)

        run.step("Light and Dark override the OS")
        _choose_theme(pg, "Dark")
        run.check(_background(pg) == dark and _pressed(pg) == "Dark", "Dark overrides OS light", pg)
        pg.emulate_media(color_scheme="dark")
        _choose_theme(pg, "Light")
        run.check(
            _background(pg) == light and _pressed(pg) == "Light", "Light overrides OS dark", pg
        )
        _choose_theme(pg, "System")
        run.check(
            _background(pg) == dark and _pressed(pg) == "System", "System follows OS dark again", pg
        )

        run.step("reload: no flash of the wrong theme")
        _choose_theme(pg, "Dark")
        pg.emulate_media(color_scheme="light")
        held: list[Route] = []  # the app's JS, held back so the first paint is the HTML alone
        pg.route("**/assets/*.js", lambda route: held.append(route))
        pg.reload(wait_until="commit")
        # The browser paints nothing before the page's stylesheet is in (render-blocking), so the
        # first paint is read once it is: before that the background is no colour at all (#42).
        pg.wait_for_function(
            "document.body !== null && document.querySelector('link[rel=stylesheet]')?.sheet"
        )
        run.check(pg.locator("#root").inner_html() == "", "app not rendered yet at first paint", pg)
        first_paint = _background(pg)
        run.check(
            first_paint == dark,
            f"first paint after reload is the stored Dark ({dark}), not {first_paint}",
            pg,
        )
        pg.unroute("**/assets/*.js")
        for route in held:
            route.fallback()
        expect(pg.locator("main h1")).to_be_visible()
        run.check(_pressed(pg) == "Dark", "reload keeps Dark selected", pg)
        pg.context.close()

        run.step("storage blocked")
        ctx = run.new_context(browser, 1440, 900, "dark")
        ctx.add_init_script(
            "Object.defineProperty(window, 'localStorage',"
            " { get() { throw new DOMException('blocked', 'SecurityError') } })"
        )
        pg = ctx.new_page()
        pg.goto(f"{run.base_url}/settings")
        expect(pg.locator("main h1")).to_be_visible()
        run.check(
            _pressed(pg) == "System" and _background(pg) == dark,
            "storage blocked falls back to System",
            pg,
        )
        _choose_theme(pg, "Light")
        run.check(_background(pg) == light, "storage blocked: switching still works", pg)
        ctx.close()


def check_theme_controls_agree(run: SmokeRun, browser: Browser) -> None:
    with run.group("theme controls agree"):
        ctx = run.new_context(browser, 1440, 900, "light")
        first, second = ctx.new_page(), ctx.new_page()
        for pg in (first, second):
            pg.goto(f"{run.base_url}/settings")
            expect(pg.locator("main h1")).to_be_visible()

        run.step("side rail click")
        _choose_theme(first, "Dark")
        run.check(
            _pressed_everywhere(first) == ["Dark", "Dark"],
            f"both controls say Dark: {_pressed_everywhere(first)}",
            first,
        )

        run.step("resize to phone")
        first.set_viewport_size({"width": 390, "height": 800})
        run.check(
            _pressed(first) == "Dark", f"phone top bar shows Dark, not {_pressed(first)}", first
        )

        run.step("other tab")
        expect(second.locator("html")).to_have_attribute("data-theme", "dark")
        run.check(
            _pressed_everywhere(second) == ["Dark", "Dark"],
            f"other tab's controls follow: {_pressed_everywhere(second)}",
            second,
        )
        _choose_theme(second, "System")
        expect(first.locator("html")).not_to_have_attribute("data-theme", "dark")
        run.check(
            _pressed_everywhere(first) == ["System", "System"],
            f"back to System syncs: {_pressed_everywhere(first)}",
            first,
        )
        ctx.close()


def check_settings_failures(run: SmokeRun, browser: Browser) -> None:
    with run.group("settings failures"):
        for scheme in ("light", "dark"):
            for size, width, height in SIZES:
                pg = run.new_page(browser, width, height, scheme)

                run.step(f"{scheme} {size}: load fails")
                with run.expect_http_errors(500):
                    pg.route(
                        "**/api/settings",
                        lambda r: r.fulfill(status=500, body="Internal Server Error"),
                    )
                    pg.goto(f"{run.base_url}/settings")
                    retry = pg.get_by_role("button", name="Retry")
                    expect(retry).to_be_visible()
                    run.check(
                        pg.get_by_text("Loading settings").count() == 0,
                        "failed load stops saying Loading",
                        pg,
                    )
                pg.unroute("**/api/settings")
                retry.click()
                field = pg.locator("#layout-template")
                expect(field).to_be_visible()

                run.step(f"{scheme} {size}: save fails")
                original = field.input_value()
                save = pg.get_by_role("button", name="Save", exact=True)
                save.click()
                expect(pg.get_by_role("status").filter(has_text="Saved")).to_be_visible()
                with run.expect_http_errors(422):
                    pg.route(
                        "**/api/settings/*",
                        lambda r: r.fulfill(
                            status=422,
                            content_type="application/json",
                            body=json.dumps({"detail": SAVE_FAILURE}),
                        ),
                    )
                    field.fill(original + "{albm}")
                    save.click()
                    expect(pg.get_by_text(SAVE_FAILURE)).to_be_visible()
                    run.check(
                        pg.get_by_text("Saved", exact=True).count() == 0,
                        "failed save doesn't say Saved",
                        pg,
                    )
                pg.unroute("**/api/settings/*")

                run.step(f"{scheme} {size}: next save succeeds")
                field.fill(original)
                save.click()
                expect(pg.get_by_text("Saved", exact=True)).to_be_visible()
                run.check(
                    pg.get_by_text("Unknown field").count() == 0, "a good save clears the error", pg
                )
                pg.context.close()


def check_replaygain_setting(run: SmokeRun, browser: Browser) -> None:
    with run.group("replaygain setting"):
        pg = run.new_page(browser, 1440, 900)
        pg.goto(f"{run.base_url}/settings")
        toggle = pg.get_by_label("Measure loudness on Accept")
        expect(toggle).to_be_checked()
        save = pg.get_by_role("button", name="Save", exact=True)

        run.step("switch it off and save")
        toggle.uncheck()
        save.click()
        expect(pg.get_by_text("Saved", exact=True)).to_be_visible()
        stored = pg.request.get(f"{run.base_url}/api/settings").json()["library.replaygain"]
        run.check(stored == "off", f"ReplayGain saved as off, not {stored}", pg)

        run.step("reload keeps it off, then back on")
        pg.reload()
        expect(toggle).not_to_be_checked()
        toggle.check()
        save.click()
        expect(pg.get_by_text("Saved", exact=True)).to_be_visible()
        stored = pg.request.get(f"{run.base_url}/api/settings").json()["library.replaygain"]
        run.check(stored == "on", f"ReplayGain saved as on, not {stored}", pg)
        pg.context.close()


def check_recently_handled_modal_closing(run: SmokeRun, browser: Browser) -> None:
    with run.group("recently handled modal closing"):
        pg = run.new_page(browser, 1440, 900)
        pg.goto(f"{run.base_url}/importer")
        opener = pg.get_by_role("button", name="Recently handled (")
        dialog = pg.locator("dialog[aria-labelledby=recently-handled-title]")
        opener.click()
        expect(dialog).to_be_visible()
        title = dialog.locator("h2").bounding_box()
        inside = (title["x"] + 5, title["y"] + title["height"] / 2)

        run.step("drag from inside out to the backdrop")
        pg.mouse.move(*inside)
        pg.mouse.down()
        pg.mouse.move(10, 10, steps=5)
        pg.mouse.up()
        run.check(dialog.is_visible(), "a text-selection drag doesn't close the modal", pg)

        run.step("drag from the backdrop in")
        pg.mouse.move(10, 10)
        pg.mouse.down()
        pg.mouse.move(*inside, steps=5)
        pg.mouse.up()
        run.check(dialog.is_visible(), "a drag ending inside doesn't close the modal", pg)

        run.step("click on the dialog's edge")
        box = dialog.bounding_box()
        pg.mouse.click(box["x"] + 2, box["y"] + box["height"] - 2)
        run.check(dialog.is_visible(), "a click on the dialog's own edge doesn't close it", pg)

        run.step("backdrop click")
        pg.mouse.click(10, 10)
        expect(dialog).to_be_hidden()

        run.step("Esc")
        opener.click()
        expect(dialog).to_be_visible()
        pg.keyboard.press("Escape")
        expect(dialog).to_be_hidden()

        run.step("Close button")
        opener.click()
        dialog.get_by_role("button", name="Close").click()
        expect(dialog).to_be_hidden()
        pg.context.close()


def check_phone_band(run: SmokeRun, browser: Browser) -> None:
    """On a phone the sticky band must stay short, and what an action opens under it must be
    scrolled into view, even when the action was clicked while scrolled down."""
    with run.group("phone band"):
        for scheme in ("light", "dark"):
            _phone_band(run, browser, scheme)


def _phone_band(run: SmokeRun, browser: Browser, scheme: str) -> None:
    pg = run.new_page(browser, 390, 700, scheme)
    pg.goto(f"{run.base_url}/importer")
    importer = ImporterPage(pg)
    band = importer.band

    def band_height() -> float:
        return band.bounding_box()["height"]

    def visible_below_band(loc, what: str) -> None:
        b, r = band.bounding_box(), loc.bounding_box()
        run.check(
            r["y"] >= b["y"] + b["height"] - 1 and r["y"] + r["height"] <= 700,
            f"{what} is visible below the band",
            pg,
        )

    run.step(f"{scheme}: Edit tags while scrolled down")
    importer.select(scenario.PLAIN_ACCEPT)
    pg.mouse.wheel(0, 900)
    importer.action("Edit tags").click()
    title_field = pg.get_by_label("Title", exact=True)  # not a row's "Pick …" tick box
    expect(title_field).to_be_in_viewport()
    pg.wait_for_timeout(600)  # the reveal scrolls smoothly
    run.check(
        band_height() < 350, f"band stays short with the form open ({band_height():.0f}px)", pg
    )
    visible_below_band(title_field, "the Title field")
    pg.get_by_role("button", name="Cancel").click()
    pg.mouse.wheel(0, -3000)

    run.step(f"{scheme}: Replace confirmation while scrolled down")
    importer.select(scenario.ALREADY_IN_LIBRARY)
    expect(pg.get_by_role("status").filter(has_text="already in your library")).to_be_visible()
    pg.mouse.wheel(0, 900)
    with run.expect_http_errors(409):
        importer.action("Accept").click()
        replace = pg.get_by_role("button", name="Replace anyway")
        expect(replace).to_be_visible()
    pg.wait_for_timeout(600)
    run.check(
        band_height() < 350, f"band stays short with the confirmation ({band_height():.0f}px)", pg
    )
    visible_below_band(replace, "Replace anyway")
    pg.get_by_role("button", name="Cancel").click()
    pg.context.close()


def check_every_module_disabled(run: SmokeRun, browser: Browser) -> None:
    """Against an app started with every module in BEARS_DISABLED_MODULES: no nav entry but
    Settings, `/` lands on Settings, each module's page says it's turned off, and nothing on any
    page asks a disabled module's API (the harness fails on the 404's console error)."""
    with run.group("every module disabled"):
        for size, width, height in SIZES:
            pg = run.new_page(browser, width, height)
            run.step(f"{size}: home")
            pg.goto(f"{run.base_url}/")
            expect(pg).to_have_url(f"{run.base_url}/settings")
            expect(pg.locator("main h1").first).to_be_visible()
            nav = "Modules" if size == "desktop" else "Sections"
            links = pg.get_by_role("navigation", name=nav).get_by_role("link")
            names = [link.text_content().strip() for link in links.all()]
            # The phone's tab bar has Settings too; the desktop rail keeps it out of "Modules".
            run.check(
                names == ([] if size == "desktop" else ["Settings"]), f"nav entries {names}", pg
            )
            for page in PAGES:
                if page == "settings":
                    continue
                run.step(f"{size}: {page}")
                pg.goto(f"{run.base_url}/{page}")
                expect(pg.locator("main h1").first).to_be_visible()
                run.check(pg.locator("[data-module-off]").count() == 1, "no turned-off note", pg)
            pg.goto(f"{run.base_url}/settings")
            expect(pg.locator("main h1").first).to_be_visible()
            pg.wait_for_timeout(300)  # any request the page makes has answered
            pg.context.close()
