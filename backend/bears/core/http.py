"""Outbound HTTP: the one place Bears makes an httpx client for a service it calls (MusicBrainz,
AcoustID, iTunes, Deezer, Discogs, cover image downloads, Navidrome, ListenBrainz, slskd).

Each service's settings live here (timeout, redirects, the Bears User-Agent MusicBrainz and
Discogs ask for, and for slskd its configured address and API key header), so a client function
only says which service it's calling: `async with http.client("deezer") as c: ...`.

Tests replace the transport with `set_transport` (an `httpx.MockTransport`), which every client
made afterwards uses; that's how the suite sees the exact request a client sends and how it stays
offline.

Calls to the rate-limited metadata services (MusicBrainz, AcoustID, iTunes, Deezer, Discogs) are
paced here, process-wide, at or under each one's published limit (`DEFAULT_PACING`), and retried
once on a timeout or a busy answer. Calls made inside `user_waiting()` (the review page's
searches) go ahead of background matching and give up after a few seconds rather than hang.
Cover image downloads, Navidrome and slskd aren't limited."""

import asyncio
import heapq
import ipaddress
import itertools
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from bears.config import settings
from bears.core import version

Service = Literal[
    "musicbrainz",
    "acoustid",
    "itunes",
    "deezer",
    "discogs",
    "covers",
    "navidrome",
    "listenbrainz",
    "slskd",
]


@dataclass(frozen=True)
class _ServiceConfig:
    timeout_s: float = 10
    # Cover URLs (the Cover Art Archive's especially) redirect to where the image lives.
    follow_redirects: bool = False
    # MusicBrainz's API etiquette, Discogs' API terms and MetaBrainz (for ListenBrainz) ask for a
    # descriptive User-Agent with contact info.
    bears_user_agent: bool = False
    # A service at an address the user configures: the `Settings` field holding its base URL,
    # used when the call doesn't pass its own `base_url`.
    base_url_setting: str | None = None
    # (header, `Settings` field holding the key): sent on every call when the key is set.
    api_key_header: tuple[str, str] | None = None
    # Refuse local and private addresses, on every redirect hop (`PrivateAddressError`): for a
    # URL the user pastes, which must not reach Bears' own host or network.
    public_only: bool = False


# Every service's client settings, in one place (pacing and retry: `Pacing` below).
_SERVICES: dict[Service, _ServiceConfig] = {
    "musicbrainz": _ServiceConfig(bears_user_agent=True),
    "acoustid": _ServiceConfig(),
    "itunes": _ServiceConfig(),
    "deezer": _ServiceConfig(),
    "discogs": _ServiceConfig(bears_user_agent=True),
    # Cover images are the only downloads of any size.
    "covers": _ServiceConfig(timeout_s=15, follow_redirects=True, public_only=True),
    "navidrome": _ServiceConfig(),
    # Not paced: a check makes a handful of calls a day. Its one retry, which also covers the
    # "Verifying your browser" page, is in `metadata_apis.listenbrainz`.
    "listenbrainz": _ServiceConfig(bears_user_agent=True),
    # The sibling slskd container: X-API-Key is its API key header, for one of the keys set in
    # slskd's web.authentication.api_keys. A short timeout: it's on the same Docker network, and
    # the Settings page waits on its status.
    "slskd": _ServiceConfig(
        timeout_s=5, base_url_setting="slskd_url", api_key_header=("X-API-Key", "slskd_api_key")
    ),
}

_transport: httpx.AsyncBaseTransport | None = None


@dataclass(frozen=True)
class Pacing:
    """How far apart calls to each rate-limited service start. A service missing from
    `min_interval_s` isn't limited."""

    min_interval_s: dict[Service, float] = field(default_factory=dict)
    # Retry: the wait before the one retry when the answer gives no Retry-After, and the most
    # Bears waits even when it does.
    retry_backoff_s: float = 1.0
    retry_wait_cap_s: float = 3.0
    # The longest a call the user is waiting on may wait (for its slot, and before its retry).
    user_wait_budget_s: float = 5.0


# The published limits, each source checked 2026-12-18.
DEFAULT_PACING = Pacing(
    min_interval_s={
        # 1 request/second on average per IP:
        # https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting
        "musicbrainz": 1.0,
        # 3 requests/second: https://acoustid.org/webservice
        "acoustid": 1 / 3,
        # "approximately 20 calls per minute":
        # https://performance-partners.apple.com/search-api
        "itunes": 3.0,
        # 50 requests per 5 seconds; Bears keeps to 10/second.
        "deezer": 0.1,
        # 60 requests per minute with a token (Discogs answered x-discogs-ratelimit: 60,
        # 2026-12-20): https://www.discogs.com/developers#page:home,header:home-rate-limiting
        "discogs": 1.0,
    },
)

_pacing = DEFAULT_PACING


class ServiceBusy(httpx.TransportError):
    """A call the user is waiting on couldn't get its turn at the service within its budget."""


class _Limiter:
    """Starts calls to one service at least `interval` seconds apart. Calls the user is waiting
    on go first; the rest go in arrival order."""

    def __init__(self, interval: float) -> None:
        self._interval = interval
        self._next_free = 0.0
        # (0 for a call the user is waiting on else 1, arrival number): the smallest goes next.
        self._queue: list[tuple[int, int]] = []
        self._arrivals = itertools.count()
        self._sleepers: set[asyncio.Future[None]] = set()

    async def acquire(self, *, user_waiting: bool, give_up_at: float | None) -> None:
        """Wait for this call's turn; raises ServiceBusy if it can't start by `give_up_at`."""
        ticket = (0 if user_waiting else 1, next(self._arrivals))
        heapq.heappush(self._queue, ticket)
        try:
            while True:
                now = time.monotonic()
                first = self._queue[0] == ticket
                if first and now >= self._next_free:
                    self._next_free = now + self._interval
                    return
                if give_up_at is not None and self._earliest_start(ticket, now) > give_up_at:
                    raise ServiceBusy("gave up waiting for a turn at the service")
                await self._sleep(self._next_free - now if first else None)
        finally:
            self._queue.remove(ticket)
            heapq.heapify(self._queue)
            self._wake_all()

    def _earliest_start(self, ticket: tuple[int, int], now: float) -> float:
        ahead = sum(1 for other in self._queue if other < ticket)
        return max(now, self._next_free) + ahead * self._interval

    async def _sleep(self, timeout: float | None) -> None:
        """Until `timeout` passes or the queue changes (None: only the latter)."""
        woken: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._sleepers.add(woken)
        try:
            await asyncio.wait([woken], timeout=timeout)
        finally:
            self._sleepers.discard(woken)

    def _wake_all(self) -> None:
        for woken in self._sleepers:
            if not woken.done():
                woken.set_result(None)


_user_waiting: ContextVar[bool] = ContextVar("bears_http_user_waiting", default=False)


@contextmanager
def user_waiting() -> Iterator[None]:
    """Mark the calls made inside as ones the user is waiting on (a request handler serving the
    page): they go ahead of background calls to the same service, and give up after
    `user_wait_budget_s` of waiting instead of hanging."""
    token = _user_waiting.set(True)
    try:
        yield
    finally:
        _user_waiting.reset(token)


# One limiter per service for the whole process, made on first use.
_limiters: dict[Service, _Limiter] = {}


def set_pacing(pacing: Pacing | None) -> None:
    """Replace the services' pacing and forget every call made so far (tests); None restores the
    published limits."""
    global _pacing
    _pacing = pacing or DEFAULT_PACING
    _limiters.clear()


def _limiter(service: Service) -> _Limiter | None:
    interval = _pacing.min_interval_s.get(service)
    if interval is None:
        return None
    if service not in _limiters:
        _limiters[service] = _Limiter(interval)
    return _limiters[service]


# Too many requests, or busy: worth one more try.
_RETRY_STATUSES = {429, 503}


def _retry_after_s(response: httpx.Response) -> float | None:
    """The answer's Retry-After in seconds; None when it's missing or a date (rare from these
    services, and the backoff is close enough)."""
    try:
        return max(0.0, float(response.headers.get("Retry-After", "")))
    except ValueError:
        return None


class _PacedClient(httpx.AsyncClient):
    """A client for a rate-limited service: each request waits for its turn from the service's
    limiter, and is retried once on a timeout or a busy answer (429/503), after Retry-After or the
    backoff, capped.

    A call the user is waiting on spends at most `user_wait_budget_s` *waiting* (for its turns
    and before its retry); past that it fails like any failed call (ServiceBusy, or the busy
    answer or timeout it got). The requests themselves aren't counted, so a call that times out
    twice still takes two client timeouts. Background calls wait as long as it takes, even
    behind a steady stream of user calls (which only come from someone clicking).

    Pacing wraps `send` (rather than being a transport) so httpx still builds its own transports,
    with the proxy settings from the environment."""

    def __init__(self, limiter: _Limiter, pacing: Pacing, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._limiter = limiter
        self._pacing = pacing

    async def send(self, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        pacing = self._pacing
        user_waiting = _user_waiting.get()
        # Seconds this call may still spend waiting; None: as long as it takes.
        budget = pacing.user_wait_budget_s if user_waiting else None

        async def take_turn() -> None:
            nonlocal budget
            started = time.monotonic()
            give_up_at = None if budget is None else started + budget
            await self._limiter.acquire(user_waiting=user_waiting, give_up_at=give_up_at)
            if budget is not None:
                budget -= time.monotonic() - started

        await take_turn()
        wait = pacing.retry_backoff_s
        try:
            response = await super().send(request, **kwargs)
        except httpx.TimeoutException:
            wait = min(wait, pacing.retry_wait_cap_s)
            if budget is not None and wait > budget:
                raise
        else:
            if response.status_code not in _RETRY_STATUSES:
                return response
            retry_after = _retry_after_s(response)
            wait = min(wait if retry_after is None else retry_after, pacing.retry_wait_cap_s)
            if budget is not None and wait > budget:
                return response
            await response.aclose()
        await asyncio.sleep(wait)
        if budget is not None:
            budget -= wait
        await take_turn()
        return await super().send(request, **kwargs)


def set_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """Send every client's requests through `transport` (tests); None restores real HTTP."""
    global _transport
    _transport = transport


def describe_error(exc: BaseException) -> str:
    """A failed call for a log line: the error's type, the status for an HTTP error answer, the
    host and path it was sent to (not the query: it can hold a key), and the message when there
    is one (an httpx timeout has none), e.g. `HTTPStatusError 503 from
    musicbrainz.org/ws/2/release`, `ReadTimeout from slskd/api/v0/searches/<id>/responses`."""
    described = type(exc).__name__
    if isinstance(exc, httpx.HTTPStatusError):
        described += f" {exc.response.status_code}"
    if isinstance(exc, httpx.HTTPError):
        try:
            url = exc.request.url
        except RuntimeError:  # an error raised without its request
            pass
        else:
            described += f" from {url.host}{url.path}"
    message = "" if isinstance(exc, httpx.HTTPStatusError) else str(exc)
    return f"{described}: {message}" if message else described


class PrivateAddressError(httpx.RequestError):
    """A `public_only` client was sent (or redirected) to a loopback, private, link-local or
    otherwise non-public address, or to `host.docker.internal`."""


# Names for the Docker host that resolve only inside a container (or not in a test at all).
_PRIVATE_NAMES = {"host.docker.internal", "gateway.docker.internal", "localhost"}


async def resolve_host(host: str) -> list[str]:
    """Every address `host` resolves to. Tests replace it (the `http_wire` fixture), so they
    never look a name up."""
    infos = await asyncio.get_running_loop().getaddrinfo(host, None)
    return [str(info[4][0]) for info in infos]


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])  # an IPv6 zone id isn't part of it
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    # `is_global` rather than a list of ranges: `is_private` misses the shared CGNAT space
    # (100.64.0.0/10), where Tailscale puts a user's own machines.
    return ip.is_global and not (ip.is_reserved or ip.is_multicast)


async def _refuse_private(request: httpx.Request) -> None:
    """An httpx request hook, so it runs for each redirect hop too. The address is checked when
    the request goes out, not pinned for the connection: a name that re-resolves in between
    could still slip through, which Bears accepts for a cover link."""
    host = request.url.host
    if host.lower().rstrip(".") in _PRIVATE_NAMES:
        raise PrivateAddressError(f"{host} is the Docker host", request=request)
    try:
        addresses = [str(ipaddress.ip_address(host))]
    except ValueError:
        addresses = await resolve_host(host)
    if not all(_is_public(a) for a in addresses):
        raise PrivateAddressError(f"{host} is a local or private address", request=request)


def musicbrainz_user_agent() -> str:
    """`Bears/<version> ( <contact> )`, the form MusicBrainz asks for. The contact is the
    project's page unless `BEARS_APP_CONTACT` names another (an email, the user's own site)."""
    contact = settings.app_contact or version.REPOSITORY_URL
    return f"Bears/{version.VERSION} ( {contact} )"


def client(service: Service, *, base_url: str = "") -> httpx.AsyncClient:
    """A client for `service`, to use as `async with`. `base_url` is for a service whose address
    is configured (Navidrome; slskd's comes from its setting when not given); the public APIs
    are called with full URLs."""
    config = _SERVICES[service]
    if not base_url and config.base_url_setting:
        base_url = getattr(settings, config.base_url_setting)
    headers: dict[str, str] = {}
    if config.bears_user_agent:
        headers["User-Agent"] = musicbrainz_user_agent()
    if config.api_key_header:
        header, key_setting = config.api_key_header
        if key := getattr(settings, key_setting):
            headers[header] = key
    options: dict[str, Any] = {
        "base_url": base_url,
        "timeout": config.timeout_s,
        "headers": headers or None,
        "follow_redirects": config.follow_redirects,
        "transport": _transport,
    }
    if config.public_only:
        options["event_hooks"] = {"request": [_refuse_private]}
    limiter = _limiter(service)
    if limiter is None:
        return httpx.AsyncClient(**options)
    return _PacedClient(limiter, _pacing, **options)
