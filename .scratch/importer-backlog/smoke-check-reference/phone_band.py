# usage: phone_band.py <base> <outdir>  -- finding 1: sticky band on a 390x700 phone
import sys, pathlib
from playwright.sync_api import sync_playwright, expect

base, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
fails, notes = [], []


def ok(cond, msg):
    (notes if cond else fails).append(("PASS " if cond else "FAIL ") + msg)


with sync_playwright() as p:
    b = p.chromium.launch()
    for scheme in ("light", "dark"):
        ctx = b.new_context(viewport={"width": 390, "height": 700}, color_scheme=scheme)
        pg = ctx.new_page()
        pg.on("console", lambda m: m.type == "error" and "409" not in m.text and fails.append(f"console: {m.text}"))
        pg.goto(base + "/importer")
        pg.wait_for_timeout(2500)
        rows = pg.locator("section div.grid > ul").first.locator("li button")
        band = pg.locator("section header")

        def band_h():
            return band.bounding_box()["height"]

        def visible_below_band(loc, what):
            bb = band.bounding_box()
            r = loc.bounding_box()
            ok(r["y"] >= bb["y"] + bb["height"] - 1 and r["y"] + r["height"] <= 700,
               f"{scheme}: {what} visible below the band (band {bb['y']:.0f}+{bb['height']:.0f}, el {r['y']:.0f}+{r['height']:.0f})")

        # Edit manually, opened while scrolled down with the band stuck
        rows.filter(has_text="Debaser").first.click()
        pg.wait_for_timeout(800)
        pg.mouse.wheel(0, 900)
        pg.wait_for_timeout(500)
        band.get_by_role("button", name="Edit manually").click()
        pg.wait_for_timeout(900)
        ok(band_h() < 350, f"{scheme}: band height with Edit open {band_h():.0f}px < 350")
        visible_below_band(pg.get_by_label("Title"), "manual edit Title field")
        pg.screenshot(path=str(out / f"phone-edit-{scheme}.png"))
        pg.mouse.wheel(0, 600)
        pg.wait_for_timeout(500)
        ok(band_h() < 350, f"{scheme}: band still short after scrolling through the form")
        pg.screenshot(path=str(out / f"phone-edit-scrolled-{scheme}.png"))
        pg.get_by_role("button", name="Cancel").click()
        pg.mouse.wheel(0, -3000)
        pg.wait_for_timeout(300)

        # Replace confirmation, Accept clicked while scrolled down
        rows.filter(has_text="Not Afraid").first.click()
        pg.wait_for_timeout(1500)
        pg.mouse.wheel(0, 900)
        pg.wait_for_timeout(500)
        band.get_by_role("button", name="Accept", exact=True).click()
        rep = pg.get_by_role("button", name="Replace anyway")
        expect(rep).to_be_visible(timeout=5000)
        pg.wait_for_timeout(900)
        ok(band_h() < 350, f"{scheme}: band height with Replace confirmation {band_h():.0f}px < 350")
        visible_below_band(rep, "Replace anyway")
        pg.screenshot(path=str(out / f"phone-replace-{scheme}.png"))
        pg.mouse.wheel(0, 600)
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(out / f"phone-replace-scrolled-{scheme}.png"))
        pg.get_by_role("button", name="Cancel").click()
        ok(pg.locator("audio").count() <= 1, f"{scheme}: <=1 audio")
        ctx.close()
    b.close()

print("\n".join(notes))
print("\n".join(fails) or "no failures, no console errors")
