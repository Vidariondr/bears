"""Theme toggle check (ticket 02). usage: check.py <base> <shots-dir>"""
import sys, pathlib, time
from playwright.sync_api import sync_playwright

base, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
LIGHT_BG, DARK_BG = "rgb(250, 250, 249)", "rgb(28, 25, 23)"
fails, errors = [], []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg, flush=True)
    if not cond:
        fails.append(msg)


def bg(pg):
    return pg.evaluate("getComputedStyle(document.body).backgroundColor")


def pressed(pg):
    loc = pg.locator("[aria-label='Theme'] [aria-pressed='true']:visible")
    return loc.text_content().strip() if loc.count() == 1 else None


def watch(pg, tag):
    pg.on("console", lambda m: m.type == "error" and errors.append(f"{tag}: {m.text}"))
    pg.on("pageerror", lambda e: errors.append(f"{tag}: {e}"))


def click(pg, name):
    pg.locator("[aria-label=Theme]:visible").get_by_role("button", name=name, exact=True).click(timeout=2000)


def run():
    with sync_playwright() as p:
        b = p.chromium.launch()

        # 1-3: default System, instant switching, System follows OS changes
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
        pg = ctx.new_page()
        watch(pg, "switch")
        pg.goto(base + "/settings")
        pg.wait_for_timeout(800)
        check(pressed(pg) == "System", "defaults to System")
        check(bg(pg) == DARK_BG, "System + OS dark -> dark")
        pg.emulate_media(color_scheme="light")
        pg.wait_for_timeout(100)
        check(bg(pg) == LIGHT_BG, "System follows OS change to light")
        click(pg, "Dark")
        check(bg(pg) == DARK_BG and pressed(pg) == "Dark", "Dark overrides OS light instantly")
        pg.emulate_media(color_scheme="dark")
        click(pg, "Light")
        check(bg(pg) == LIGHT_BG and pressed(pg) == "Light", "Light overrides OS dark instantly")
        click(pg, "System")
        check(bg(pg) == DARK_BG and pressed(pg) == "System", "back to System follows OS dark")

        # 4: reload keeps choice; first paint already right (app JS delayed 3s)
        click(pg, "Dark")
        pg.emulate_media(color_scheme="light")

        held = []  # app JS requests held back until after the first-paint checks
        pg.route("**/assets/*.js", lambda r: held.append(r))
        pg.reload(wait_until="commit")
        pg.wait_for_timeout(700)
        check(pg.locator("#root").inner_html() == "", "app not rendered yet (first paint)")
        check(bg(pg) == DARK_BG, "first paint after reload is Dark (no flash)")
        pg.screenshot(path=str(out / "first-paint-dark-over-os-light.png"))
        pg.unroute("**/assets/*.js")  # lets the held requests through
        pg.wait_for_timeout(1500)
        check(pressed(pg) == "Dark", "reload keeps Dark selected in the control")
        ctx.close()

        # 5: storage blocked -> System, no errors, switching still works
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
        ctx.add_init_script(
            "Object.defineProperty(window,'localStorage',"
            "{get(){throw new DOMException('blocked','SecurityError')}})"
        )
        pg = ctx.new_page()
        watch(pg, "nostorage")
        pg.goto(base + "/settings")
        pg.wait_for_timeout(800)
        check(pressed(pg) == "System" and bg(pg) == DARK_BG, "storage blocked -> System")
        click(pg, "Light")
        check(bg(pg) == LIGHT_BG, "storage blocked -> switching still works")
        ctx.close()

        # screenshots: Light/Dark chosen via the control against the opposite OS setting
        for theme in ("Light", "Dark"):
            for name, w, h in (("desktop", 1440, 900), ("narrow", 390, 844)):
                os_scheme = "dark" if theme == "Light" else "light"
                ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=os_scheme)
                pg = ctx.new_page()
                watch(pg, f"{theme}/{name}")
                pg.goto(base + "/settings")
                pg.wait_for_timeout(600)
                click(pg, theme)
                for path in ("/importer", "/settings", "/discovery"):
                    pg.goto(base + path)
                    pg.wait_for_timeout(1500)
                    if path == "/importer" and pg.locator("ul li button").count():
                        pg.locator("ul li button").first.click()
                        pg.wait_for_timeout(1200)
                        if pg.locator("audio").count() > 1:
                            errors.append(f"{theme}/{name}: >1 audio")
                    pg.screenshot(
                        path=str(out / f"{path[1:]}-{theme.lower()}-{name}.png"), full_page=True
                    )
                ctx.close()
        b.close()


try:
    run()
except Exception as e:  # a missing control etc. counts as a failure, not a crash
    check(False, f"exception: {e}".splitlines()[0])
check(not errors, "no console errors" + ("" if not errors else ": " + "; ".join(errors)))
print("RESULT:", "FAIL" if fails else "OK")
