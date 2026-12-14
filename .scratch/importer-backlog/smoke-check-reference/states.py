"""usage: states.py <base> <outdir> -- all 4 row states + error band/Retry (mocked API) and the
empty state, light + dark."""
import sys, json, pathlib
from playwright.sync_api import sync_playwright

base, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
errors, retries = [], []


def mutate(route, mode):
    resp = route.fetch()
    data = resp.json()
    if mode == "empty":
        data = []
    else:
        data[0]["status"] = "error"
        data[0]["error"] = "Could not read the file's tags."
        data[1]["status"] = "matching"
    route.fulfill(response=resp, body=json.dumps(data))


with sync_playwright() as p:
    b = p.chromium.launch()
    for scheme in ("light", "dark"):
        for mode in ("states", "empty"):
            pg = b.new_page(viewport={"width": 1440, "height": 900}, color_scheme=scheme)
            pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.route("**/api/importer/pending", (lambda m: lambda r: mutate(r, m))(mode))
            pg.goto(f"{base}/importer")
            pg.wait_for_timeout(2500)
            if mode == "states":
                kinds = pg.evaluate("[...document.querySelectorAll('[data-status]')].map(e => e.dataset.status + ':' + e.querySelector('svg').dataset.shape)")
                print(scheme, sorted(set(kinds)))
                pg.locator("section div.grid > ul").first.screenshot(path=str(out / f"list-{scheme}.png"))
                pg.locator("section div.grid > ul li button").first.click()
                pg.wait_for_timeout(800)
                retry = pg.locator("section header").get_by_role("button", name="Retry")
                print(scheme, "Retry visible in band:", retry.is_visible())
                pg.screenshot(path=str(out / f"error-{scheme}.png"))
                if scheme == "light":
                    pg.on("request", lambda r: "retry" in r.url and r.method == "POST" and retries.append(r.url))
                    retry.click()
                    pg.wait_for_timeout(1500)
                    print("Retry POST sent:", retries)
            else:
                pg.screenshot(path=str(out / f"empty-{scheme}.png"))
            pg.close()
    b.close()
print("\n".join(errors) or "no console errors")
