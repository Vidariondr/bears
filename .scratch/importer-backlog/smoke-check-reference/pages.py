"""usage: pages.py <base> <outdir> -- screenshot importer/settings/stub pages, light+dark, desktop+phone."""
import sys, pathlib
from playwright.sync_api import sync_playwright

base, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
errors = []
PAGES = ["importer", "settings", "discovery", "downloader", "tag-editor", "audio-editor"]
with sync_playwright() as p:
    b = p.chromium.launch()
    for scheme in ("light", "dark"):
        for size, w, h in (("desktop", 1440, 900), ("phone", 390, 844)):
            ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme)
            pg = ctx.new_page()
            tag = f"{scheme}/{size}"
            pg.on("console", lambda m, t=tag: m.type == "error" and errors.append(f"{t}: {m.text}"))
            pg.on("pageerror", lambda e, t=tag: errors.append(f"{t}: {e}"))
            for page in PAGES:
                pg.goto(f"{base}/{page}")
                pg.wait_for_timeout(1500)
                if page == "importer" and pg.locator("ul li button").count():
                    pg.locator("ul li button").first.click()
                    pg.wait_for_timeout(1000)
                sw = pg.evaluate("document.documentElement.scrollWidth")
                if sw > w:
                    errors.append(f"{tag} {page}: horizontal scroll {sw}>{w}")
                if pg.locator("audio").count() > 1:
                    errors.append(f"{tag} {page}: >1 audio")
                pg.screenshot(path=str(out / f"{page}-{scheme}-{size}.png"), full_page=(page != "importer"))
            ctx.close()
    b.close()
print("\n".join(errors) or "no errors")
