# usage: settings_errors.py <base> <shots>  -- findings 6+7: Settings load/save failures
import json, pathlib, sys
from playwright.sync_api import sync_playwright, expect

base, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
fails = []


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    cond or fails.append(msg)


with sync_playwright() as p:
    b = p.chromium.launch()
    for scheme in ("light", "dark"):
        for name, w, h in (("desktop", 1440, 900), ("narrow", 390, 844)):
            ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme)
            pg = ctx.new_page()
            # 7: initial load fails -> error with Retry; Retry after recovery loads
            pg.route("**/api/settings", lambda r: r.fulfill(status=500, body="Internal Server Error"))
            pg.goto(base + "/settings")
            pg.wait_for_timeout(1000)
            retry = pg.get_by_role("button", name="Retry")
            ok(retry.count() == 1 and pg.get_by_text("Loading settings").count() == 0,
               f"{scheme}/{name}: failed load shows an error with Retry")
            pg.screenshot(path=str(out / f"settings-load-error-{scheme}-{name}.png"))
            pg.unroute("**/api/settings")
            if retry.count():
                retry.click()
            expect(pg.locator("#layout-template")).to_be_visible(timeout=3000)
            ok(True, f"{scheme}/{name}: Retry loads the settings")

            # 6: a good save shows Saved; a failed save then clears it and shows the error
            field = pg.locator("#layout-template")
            original = field.input_value()
            pg.get_by_role("button", name="Save", exact=True).click()
            expect(pg.get_by_role("status").filter(has_text="Saved")).to_be_visible(timeout=3000)
            pg.route("**/api/settings/*", lambda r: r.fulfill(
                status=422, content_type="application/json",
                body=json.dumps({"detail": "Unknown field {albm} in the layout template"})))
            field.fill(original + "{albm}")
            pg.get_by_role("button", name="Save", exact=True).click()
            pg.wait_for_timeout(700)
            ok(pg.get_by_text("Saved", exact=True).count() == 0, f"{scheme}/{name}: failed save doesn't say Saved")
            ok(pg.get_by_text("Unknown field {albm} in the layout template").count() == 1,
               f"{scheme}/{name}: failed save shows the server's reason")
            pg.screenshot(path=str(out / f"settings-save-error-{scheme}-{name}.png"))
            pg.unroute("**/api/settings/*")
            field.fill(original)
            pg.get_by_role("button", name="Save", exact=True).click()
            pg.wait_for_timeout(700)
            ok(pg.get_by_text("Saved", exact=True).count() == 1
               and pg.get_by_text("Unknown field").count() == 0, f"{scheme}/{name}: next good save clears the error")
            ctx.close()
    b.close()
print("RESULT:", "FAIL" if fails else "OK")
