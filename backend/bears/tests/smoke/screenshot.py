"""`scripts/screenshot PATH...`: a full-page PNG of each page of a running app (by default
`scripts/dev`'s web URL), and every console error and uncaught page error per path.

Exits 1 if any page logged an error or failed to load, 2 on bad arguments. Starts nothing
itself: run `scripts/dev` first. Screenshots go to the gitignored `.screenshots/`.
"""

import argparse
import re
import sys
from contextlib import suppress
from pathlib import Path

from playwright.sync_api import Browser, ConsoleMessage, Error, Page, Response, sync_playwright

from bears.tests.smoke.browser import launch_chromium, playwright_mismatch
from bears.tests.smoke.harness import HTTP_ERROR as _HTTP_ERROR

REPO = Path(__file__).resolve().parents[4]
DEFAULT_BASE = "http://localhost:5173"
DEFAULT_OUT = REPO / ".screenshots"
DEFAULT_WIDTH = 1400
HEIGHT = 900
# Below `md` (768px), where the side rail becomes the top bar.
PHONE_WIDTH = 390
PHONE_HEIGHT = 844
LOAD_TIMEOUT_MS = 15_000
SETTLE_TIMEOUT_MS = 10_000
# How long a click gets to show its spinner before the page counts as settled without one.
CLICK_SPINNER_MS = 3_000


def shot_name(path: str, phone: bool = False, dark: bool = False) -> str:
    """`/discovery/search?q=avicii` → `discovery-search-q-avicii.png`; `/` → `home.png`."""
    stem = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "home"
    return stem + "-phone" * phone + "-dark" * dark + ".png"


def shoot(
    browser: Browser,
    url: str,
    out: Path,
    width: int,
    height: int,
    *,
    dark: bool = False,
    click: str | None = None,
) -> list[str]:
    """Saves the page at `url` to `out`, in the OS's light or `dark` scheme (the app's default
    System theme follows it), after clicking the element `click` selects, if any; returns its
    errors (a failed load, or nothing to click, is one)."""
    problems: list[str] = []
    page = browser.new_context(
        viewport={"width": width, "height": height}, color_scheme="dark" if dark else "light"
    ).new_page()
    # Chromium's console line for an error status leaves out the request: name the earliest
    # error response with that status not yet named.
    error_responses: list[Response] = []

    def on_console(msg: ConsoleMessage) -> None:
        if msg.type != "error":
            return
        http = _HTTP_ERROR.search(msg.text)
        status = int(http.group(1)) if http else None
        response = next((r for r in error_responses if r.status == status), None)
        if response is None:
            problems.append(f"console error: {msg.text}")
            return
        error_responses.remove(response)
        problems.append(f"console error: {msg.text} ({response.request.method} {response.url})")

    page.on("response", lambda r: error_responses.append(r) if r.status >= 400 else None)
    page.on("console", on_console)
    page.on("pageerror", lambda exc: problems.append(f"uncaught page error: {exc}"))
    try:
        response = page.goto(url, wait_until="load", timeout=LOAD_TIMEOUT_MS)
    except Error as exc:
        page.context.close()
        reason = exc.message.splitlines()[0]
        if "ERR_CONNECTION_REFUSED" in reason:
            reason += " (is scripts/dev running?)"
        return [*problems, f"page failed to load: {reason}"]
    if response is not None and response.status >= 400:
        problems.append(f"page failed to load: HTTP {response.status}")
    _settle(page)
    if click is not None:
        try:
            page.locator(click).first.click(timeout=SETTLE_TIMEOUT_MS)
        except Error as exc:
            page.context.close()
            return [*problems, f"nothing to click: {exc.message.splitlines()[0]}"]
        _settle(page, clicked=True)
    page.screenshot(path=str(out), full_page=True)
    print(f"  {out}")
    page.context.close()
    return problems


def _settle(page: Page, *, clicked: bool = False) -> None:
    """Until the network is idle and no spinner (`animate-spin`) shows: a request the page
    makes after another one answers (Loading the Release… after the album) starts after the
    network went idle. After a click, the network is still idle from the page load, so both
    waits would pass before the click's requests even start: first give the click's spinner up
    to `CLICK_SPINNER_MS` to appear (a click that shows none just costs that wait)."""
    spinner = page.locator(".animate-spin").first
    try:
        if clicked:
            with suppress(Error):
                spinner.wait_for(state="attached", timeout=CLICK_SPINNER_MS)
        page.wait_for_load_state("networkidle", timeout=SETTLE_TIMEOUT_MS)
        spinner.wait_for(state="hidden", timeout=SETTLE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=SETTLE_TIMEOUT_MS)
    except Error:
        print(f"  note: still busy after {SETTLE_TIMEOUT_MS // 1000}s; shot anyway")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scripts/screenshot",
        description="Full-page PNGs of pages of a running Bears (start it with scripts/dev), "
        "and their console and page errors. Exits 1 if any page had errors or failed to load.",
    )
    parser.add_argument("paths", nargs="+", metavar="PATH", help="e.g. /library")
    parser.add_argument("--base", default=DEFAULT_BASE, help=f"default {DEFAULT_BASE}")
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="default .screenshots/ (gitignored)"
    )
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, help="default 1400")
    parser.add_argument(
        "--phone", action="store_true", help=f"also a {PHONE_WIDTH}px wide shot per path"
    )
    parser.add_argument("--dark", action="store_true", help="in the dark theme")
    parser.add_argument(
        "--click", metavar="SELECTOR", help="click this element first (a Playwright selector)"
    )
    args = parser.parse_args(argv)

    mismatch = playwright_mismatch()
    if mismatch:
        print(f"screenshot: {mismatch}", file=sys.stderr)
        return 2
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    base = args.base.rstrip("/")
    sizes = [(False, args.width, HEIGHT)]
    if args.phone:
        sizes.append((True, PHONE_WIDTH, PHONE_HEIGHT))

    failed = 0
    with sync_playwright() as p:
        browser = launch_chromium(p)
        for path in args.paths:
            path = path if path.startswith("/") else f"/{path}"
            for phone, width, height in sizes:
                url = base + path
                print(f"{url} ({width}px)")
                problems = shoot(
                    browser,
                    url,
                    out_dir / shot_name(path, phone, dark=args.dark),
                    width,
                    height,
                    dark=args.dark,
                    click=args.click,
                )
                for problem in problems:
                    print(f"  ✗ {problem}")
                failed += bool(problems)
        browser.close()

    if failed:
        print(f"screenshot: {failed} page(s) had errors")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
