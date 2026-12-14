# usage: modal_close.py <base>  -- finding 5: only a real backdrop click closes the Recently handled modal
import re, sys
from playwright.sync_api import sync_playwright, expect

base = sys.argv[1]
fails = []


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    cond or fails.append(msg)


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto(base + "/importer")
    pg.wait_for_timeout(2000)
    opener = pg.get_by_role("button", name=re.compile(r"^Recently handled \("))
    dialog = pg.locator("dialog")

    # drag that starts on the dialog's text and ends on the backdrop (text selection)
    opener.click()
    expect(dialog).to_be_visible()
    t = dialog.locator("h2").bounding_box()
    pg.mouse.move(t["x"] + 5, t["y"] + t["height"] / 2)
    pg.mouse.down()
    pg.mouse.move(10, 10, steps=5)
    pg.mouse.up()
    pg.wait_for_timeout(200)
    ok(dialog.is_visible(), "drag from inside to the backdrop keeps the modal open")

    # drag that starts on the backdrop and ends inside
    pg.mouse.move(10, 10)
    pg.mouse.down()
    pg.mouse.move(t["x"] + 5, t["y"] + t["height"] / 2, steps=5)
    pg.mouse.up()
    pg.wait_for_timeout(200)
    ok(dialog.is_visible(), "drag from the backdrop to inside keeps the modal open")

    # click on the dialog's own edge (padding area of the box, not a child)
    box = dialog.bounding_box()
    pg.mouse.click(box["x"] + 2, box["y"] + box["height"] - 2)
    pg.wait_for_timeout(200)
    ok(dialog.is_visible(), "click on the dialog's edge keeps it open")

    # real backdrop click closes
    pg.mouse.click(10, 10)
    pg.wait_for_timeout(200)
    ok(dialog.is_hidden(), "click on the backdrop closes the modal")

    # Esc still closes; reopening works
    opener.click()
    pg.keyboard.press("Escape")
    ok(dialog.is_hidden(), "Esc closes")
    b.close()
print("RESULT:", "FAIL" if fails else "OK")
