# usage: theme_sync.py <base>  -- finding 2: both theme controls and other tabs agree
import sys
from playwright.sync_api import sync_playwright

base = sys.argv[1]
fails = []


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    cond or fails.append(msg)


def pressed_all(pg):
    # every mounted control (rail + phone top bar), hidden or not
    return pg.evaluate(
        "[...document.querySelectorAll('[aria-label=Theme]')].map(g => g.querySelector('[aria-pressed=true] .sr-only, [aria-pressed=true]').textContent.trim())"
    )


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
    a = ctx.new_page()
    errs = []
    a.on("console", lambda m: m.type == "error" and errs.append(m.text))
    a.goto(base + "/settings")
    c = ctx.new_page()
    c.goto(base + "/settings")
    a.wait_for_timeout(800)
    ok(pressed_all(a) == ["System", "System"], f"start: {pressed_all(a)}")
    a.locator("[aria-label=Theme]:visible").get_by_role("button", name="Dark", exact=True).click()
    a.wait_for_timeout(200)
    ok(pressed_all(a) == ["Dark", "Dark"], f"after rail click both controls say Dark: {pressed_all(a)}")
    a.set_viewport_size({"width": 390, "height": 800})
    a.wait_for_timeout(200)
    vis = a.locator("[aria-label=Theme]:visible [aria-pressed=true]").inner_text().strip()
    ok(vis == "Dark", f"phone top-bar control shows Dark after resize: {vis!r}")
    c.wait_for_timeout(300)
    ok(pressed_all(c) == ["Dark", "Dark"], f"other tab follows: {pressed_all(c)}")
    ok(c.evaluate("document.documentElement.getAttribute('data-theme')") == "dark", "other tab applies dark")
    c.locator("[aria-label=Theme]:visible").get_by_role("button", name="System", exact=True).click()
    a.wait_for_timeout(300)
    ok(pressed_all(a) == ["System", "System"] and a.evaluate("document.documentElement.getAttribute('data-theme')") is None,
       f"back to System in the other tab syncs: {pressed_all(a)}")
    ok(not errs, f"no console errors {errs}")
    b.close()
print("RESULT:", "FAIL" if fails else "OK")
