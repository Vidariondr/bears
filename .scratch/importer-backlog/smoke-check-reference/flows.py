# usage: flows.py <base> <outdir>  -- walks every importer flow; mutates the run dir.
import re, sys, pathlib
from playwright.sync_api import sync_playwright, expect

base, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
errors, notes = [], []


def ok(cond, msg):
    (notes if cond else errors).append(("PASS " if cond else "FAIL ") + msg)


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 800}, color_scheme="light")
    pg = ctx.new_page()
    pg.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))
    pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    pg.goto(base + "/importer" + (f"?look={sys.argv[3]}" if len(sys.argv) > 3 else ""))
    pg.wait_for_timeout(2500)

    incoming = pg.locator("section div.grid > ul").first
    rows = incoming.locator("li button")
    band = pg.locator("section header"); detail = band.locator("xpath=..")

    def row(name):
        return rows.filter(has_text=name).first

    def select(name):
        row(name).click()
        pg.wait_for_timeout(700)
        n = pg.locator("audio").count()
        ok(n <= 1, f"select {name}: {n} audio element(s)")

    def gone(name, timeout=15000):
        expect(rows.filter(has_text=name)).to_have_count(0, timeout=timeout)

    dot_for = {"Error": "error", "No match found": "no_match", "Awaiting review": "awaiting_review", "Match": "matching"}
    for i in range(rows.count()):
        r = rows.nth(i)
        text = r.inner_text()
        dot = r.locator("[data-status]").get_attribute("data-status") or ""
        img = r.locator("img, [role=img]").count()
        want = next(v for k, v in dot_for.items() if k in text)
        ok(want in dot and img >= 1, f"row {text.splitlines()[0]!r}: dot {want}, thumbnail")

    # Select / switch every track: never more than one player
    for i in range(rows.count()):
        rows.nth(i).click()
        pg.wait_for_timeout(500)
        ok(pg.locator("audio").count() <= 1, f"switch to row {i}: <=1 audio")

    # Switch Candidate: band cover + list thumbnail follow it
    select("Lose Yourself")
    cands = pg.locator("section button[aria-pressed]")
    before = band.locator("img").first.get_attribute("src")
    cands.nth(1).click()
    pg.wait_for_timeout(500)
    after = band.locator("img").first.get_attribute("src")
    thumb = row("Lose Yourself").locator("img").get_attribute("src")
    ok(cands.nth(1).get_attribute("aria-pressed") == "true", "switch Candidate selects it")
    ok(before != after and thumb == after, "band cover + list thumbnail follow the selected Candidate")
    cands.nth(0).click()

    # Seekbar width cap
    w = pg.locator("input[aria-label=Seek]").bounding_box()["width"]
    ok(w <= 321, f"seekbar width {w}px <= 20rem at 1440px")

    # Play, then switch track: the old player stops, still one <audio>
    pg.get_by_role("button", name="Play").click()
    pg.wait_for_timeout(2000)
    t = pg.evaluate("document.querySelector('audio').currentTime")
    ok(t > 0, f"playback advances (currentTime={t:.2f})")
    select("Debaser")
    ok(pg.evaluate("[...document.querySelectorAll('audio')].every(a => a.paused)"), "switching track stops playback")

    # Sticky band at desktop: scroll the page, Accept stays in view
    pg.set_viewport_size({"width": 1440, "height": 420})
    select("Not Afraid")
    pg.mouse.wheel(0, 500)
    pg.wait_for_timeout(500)
    top = band.bounding_box()["y"]
    acc = pg.get_by_role("button", name="Accept", exact=True).bounding_box()
    ok(pg.evaluate("scrollY") > 100 and abs(top) < 1 and 0 <= acc["y"] < 420, f"desktop: band sticks (top={top}, scrollY={pg.evaluate('scrollY')})")
    pg.screenshot(path=str(out / "sticky-scrolled-light-desktop.png"))
    pg.set_viewport_size({"width": 1440, "height": 800})
    pg.mouse.wheel(0, -2000)

    # Manual search appends Candidates and selects the first new one
    select("untitled 06")
    n0 = cands.count()
    pg.get_by_placeholder(re.compile("Search iTunes")).fill("Pixies Debaser")
    pg.get_by_placeholder(re.compile("Search iTunes")).press("Enter")
    expect(cands).not_to_have_count(n0, timeout=25000)
    ok(cands.nth(n0).get_attribute("aria-pressed") == "true", f"manual search appended {cands.count() - n0} Candidates, first new one selected")
    pg.screenshot(path=str(out / "manual-search-light-desktop.png"), full_page=True)
    sel = pg.locator("section div.grid > ul").first.locator("li button[aria-current=true]")
    ok(sel.inner_text().splitlines()[0] == "Debaser", "row title follows the searched Candidate")
    cands.nth(0).click()  # back to its own Candidate, so "Debaser" names one row again
    pg.wait_for_timeout(300)

    # No match found state
    select("No match found")
    ok(pg.get_by_text("No match found").first.is_visible(), "no-match panel shown")
    pg.screenshot(path=str(out / "no-match-light-desktop.png"), full_page=True)

    # Edit manually opens the form in the band; Cancel brings the buttons back
    select("Debaser")
    pg.get_by_role("button", name="Edit manually").click()
    ok(detail.get_by_role("button", name="Save & Accept").count() == 1 and band.get_by_role("button", name="Save & Accept").count() == 0, "manual edit form sits under the band")
    pg.screenshot(path=str(out / "manual-edit-light-desktop.png"))
    detail.get_by_role("button", name="Cancel").click()
    ok(band.get_by_role("button", name="Accept", exact=True).count() == 1, "Cancel restores actions")

    # Already in library -> Accept -> 409 -> Replace confirmation; Cancel; then Replace anyway
    select("Not Afraid")
    expect(detail.get_by_role("status")).to_be_visible(timeout=5000)
    ok(True, "already-in-library warning under the band")
    band.get_by_role("button", name="Accept", exact=True).click()
    expect(detail.get_by_role("button", name="Replace anyway")).to_be_visible(timeout=5000)
    pg.screenshot(path=str(out / "replace-confirmation-light-desktop.png"))
    detail.get_by_role("button", name="Cancel").click()
    band.get_by_role("button", name="Accept", exact=True).click()
    detail.get_by_role("button", name="Replace anyway").click()
    gone("Not Afraid")
    ok(True, "Replace anyway accepts Not Afraid")

    # Reject, then Undo from the modal
    select("Debaser")
    band.get_by_role("button", name="Reject").click()
    gone("Debaser")
    ok(True, "Reject removes Debaser")
    opener = pg.get_by_role("button", name=re.compile(r"^Recently handled \("))
    dialog = pg.locator("dialog")
    pg.wait_for_timeout(5500)  # let the poll pick the reject up
    opener.click()
    expect(dialog).to_be_visible()
    pg.screenshot(path=str(out / "recently-handled-modal-light-desktop.png"))
    pg.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    ok(True, "Esc closes the modal")
    opener.click()
    dialog.get_by_role("button", name="Close").click()
    expect(dialog).to_be_hidden()
    ok(True, "Close button closes the modal")
    opener.click()
    pg.mouse.click(10, 10)
    expect(dialog).to_be_hidden()
    ok(True, "Clicking outside closes the modal")
    opener.click()
    dialog.locator("li").filter(has_text="Debaser").get_by_role("button", name="Undo").click()
    expect(rows.filter(has_text="Debaser")).to_have_count(1, timeout=15000)
    ok(True, "Undo from the modal restores Debaser")
    pg.keyboard.press("Escape")

    # Plain Accept
    select("Lose Yourself")
    band.get_by_role("button", name="Accept", exact=True).click()
    gone("Lose Yourself")
    ok(True, "Accept moves Lose Yourself into the library")

    # Manual edit: Save & Accept
    select("Tame")
    band.get_by_role("button", name="Edit manually").click()
    detail.get_by_label("Title").fill("Tame (edited)")
    detail.get_by_role("button", name="Save & Accept").click()
    gone("Tame")
    ok(True, "Save & Accept accepts Tame")
    pg.wait_for_timeout(5500)
    opener.click()
    ok(dialog.get_by_text("Tame (edited)").count() >= 1, "modal shows the accepted tags")
    pg.screenshot(path=str(out / "recently-handled-accepted-light-desktop.png"))
    pg.keyboard.press("Escape")

    # Error state: Retry
    if "Error" in row("Unreadable").inner_text():
        select("Unreadable")
        ok(band.get_by_role("button", name="Retry").is_visible(), "error state shows Retry in the band")
        pg.screenshot(path=str(out / "error-light-desktop.png"), full_page=True)
        band.get_by_role("button", name="Retry").click()
        expect(row("Unreadable")).not_to_contain_text("Error", timeout=30000)
        ok(True, "Retry re-runs matching")
    else:
        notes.append("SKIP error/Retry: no Incoming track in error state in this run")

    # WAV: no Accept
    select("voice memo")
    ok(band.get_by_role("button", name="Accept", exact=True).count() == 0, "WAV hides Accept")

    # Rescan
    pg.get_by_role("button", name="Rescan folder").click()
    expect(pg.get_by_role("button", name="Rescan folder")).to_be_enabled(timeout=15000)
    ok(True, "Rescan folder")
    ok(pg.locator("audio").count() <= 1, "<=1 audio at the end")
    b.close()

print("\n".join(notes))
print("\n".join(errors) or "no failures, no console errors")
