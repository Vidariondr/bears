"""What every smoke check shares: failures labelled by group, page and step; a watch for browser
console errors (an HTTP error status named with its request), uncaught page errors, more than
one audio player and any request that would leave the machine. A failure is recorded and the run
goes on, so one run reports every broken check. No screenshots are ever taken.
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

from playwright.sync_api import Browser, BrowserContext, ConsoleMessage, Page, Response, Route

# Reports as soon as more than one <audio> element is on the page at once, however briefly it
# lasts, and again only once the count drops back.
_AUDIO_WATCH = """
(() => {
  let reported = false
  const check = () => {
    const n = document.querySelectorAll('audio').length
    if (n > 1 && !reported) { reported = true; window.__bearsTooManyAudio(n) }
    if (n <= 1) reported = false
  }
  new MutationObserver(check).observe(document, { childList: true, subtree: true })
})()
"""

# Chromium's own console line for a fetch that got an error status.
_HTTP_ERROR = re.compile(r"Failed to load resource: the server responded with a status of (\d+)")

DEFAULT_TIMEOUT_MS = 10_000


class SmokeRun:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.failures: list[str] = []
        self.passed = 0
        self._group = "setup"
        self._step = ""
        self._expected_http_errors: set[int] = set()

    # Labels -----------------------------------------------------------------------------------

    def _where(self, page: Page | None = None) -> str:
        parts = [self._group]
        if page is not None and not page.is_closed():
            parts.append(urlsplit(page.url).path or "/")
        if self._step:
            parts.append(self._step)
        return " › ".join(parts)

    def fail(self, what: str, page: Page | None = None) -> None:
        self.failures.append(f"{self._where(page)}: {what}")

    def check(self, ok: bool, what: str, page: Page | None = None) -> None:
        if ok:
            self.passed += 1
        else:
            self.fail(what, page)

    @contextmanager
    def group(self, name: str) -> Iterator[None]:
        """One group of checks. An exception (a timeout, a missing element) ends the group as a
        failure at the step it happened in; the next group still runs."""
        self._group, self._step = name, ""
        print(f"smoke: {name}", flush=True)
        try:
            yield
        except Exception as exc:
            self.fail(f"stopped: {str(exc).strip().splitlines()[0]}")
        finally:
            self._step = ""

    def step(self, name: str) -> None:
        self._step = name

    @contextmanager
    def expect_http_errors(self, *statuses: int) -> Iterator[None]:
        """Within this block, the browser's console line for a response with one of these
        statuses is expected (e.g. the 409 that leads to Replace anyway), not a failure."""
        previous = self._expected_http_errors
        self._expected_http_errors = previous | set(statuses)
        try:
            yield
        finally:
            self._expected_http_errors = previous

    # Browser ----------------------------------------------------------------------------------

    def new_context(
        self, browser: Browser, width: int, height: int, color_scheme: str = "light"
    ) -> BrowserContext:
        ctx = browser.new_context(
            viewport={"width": width, "height": height}, color_scheme=color_scheme
        )
        ctx.set_default_timeout(DEFAULT_TIMEOUT_MS)
        ctx.route("**/*", self._only_local)
        ctx.expose_binding(
            "__bearsTooManyAudio",
            lambda source, n: self.fail(f"{n} audio players on the page", source["page"]),
        )
        ctx.add_init_script(_AUDIO_WATCH)
        ctx.on("page", self._watch_console)
        return ctx

    def new_page(
        self, browser: Browser, width: int, height: int, color_scheme: str = "light"
    ) -> Page:
        return self.new_context(browser, width, height, color_scheme).new_page()

    def _only_local(self, route: Route) -> None:
        if route.request.url.startswith(self.base_url):
            route.fallback()
        else:
            self.fail(f"request left the machine: {route.request.url}")
            route.abort()

    def _watch_console(self, page: Page) -> None:
        # Chromium's console line for an error status leaves out the request, so each one is
        # matched to the earliest error response with its status not yet named.
        error_responses: list[Response] = []

        def on_response(response: Response) -> None:
            if response.status >= 400:
                error_responses.append(response)

        def on_console(msg: ConsoleMessage) -> None:
            if msg.type != "error":
                return
            http = _HTTP_ERROR.search(msg.text)
            if http:
                status = int(http.group(1))
                response = next((r for r in error_responses if r.status == status), None)
                if response is not None:
                    error_responses.remove(response)
                if status in self._expected_http_errors:
                    return
                if response is not None:
                    request = response.request
                    self.fail(f"console error: {msg.text} ({request.method} {response.url})", page)
                    return
            self.fail(f"console error: {msg.text}", page)

        page.on("response", on_response)
        page.on("console", on_console)
        page.on("pageerror", lambda exc: self.fail(f"uncaught page error: {exc}", page))
