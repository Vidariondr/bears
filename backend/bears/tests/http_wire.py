"""The offline stand-in for every outbound HTTP request (`bears.core.http`'s transport), and the
recorded real responses under `fixtures/http/`.

Every test gets a `Wire` (the `http_wire` fixture, installed for every test but the live ones).
It records each request a client sends; a test that expects requests gives it a reply with
`respond`. A request with no reply set fails the test, even when the code under test swallowed
the error (Candidate sources never raise), so the suite can't quietly go online.

The fixture also turns `bears.core.http`'s pacing and retry off, so a 503 fails at once; a test
of either sets them with `http.set_pacing` (see `tests/core/test_outbound_pacing.py`).
ListenBrainz's own one retry still happens, without its pause."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

RECORDED = Path(__file__).parent / "fixtures" / "http"

Handler = Callable[[httpx.Request], httpx.Response]


def recorded(name: str) -> Any:
    """A recorded real response, e.g. `recorded("itunes/search_song")`; each service folder's
    README says which request it came from and when."""
    return json.loads((RECORDED / f"{name}.json").read_text())


class Wire:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.unanswered: list[httpx.Request] = []
        self._handler: Handler | None = None
        self.transport = httpx.MockTransport(self._handle)

    def respond(self, reply: Handler | Any) -> None:
        """Answer every request: with `reply(request)` if it's callable, else `reply` as JSON."""
        if callable(reply):
            self._handler = reply
        else:
            self._handler = lambda _request: httpx.Response(200, json=reply)

    @property
    def request(self) -> httpx.Request:
        """The only request sent (fails if there were none or several)."""
        assert len(self.requests) == 1, [str(r.url) for r in self.requests]
        return self.requests[0]

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self._handler is None:
            self.unanswered.append(request)
            raise httpx.ConnectError(
                "tests are offline: no reply set on http_wire", request=request
            )
        return self._handler(request)
