"""Outbound HTTP: the one place Bears makes an httpx client for a service it calls (MusicBrainz,
AcoustID, iTunes, Deezer, cover image downloads, Navidrome).

Each service's settings live here (timeout, redirects, the MusicBrainz User-Agent), so a client
function only says which service it's calling: `async with http.client("deezer") as c: ...`.

Tests replace the transport with `set_transport` (an `httpx.MockTransport`), which every client
made afterwards uses; that's how the suite sees the exact request a client sends and how it stays
offline. This is also the choke point for anything every outbound call should share (rate
limiting and retry, importer backlog issue 16)."""

from dataclasses import dataclass
from typing import Literal

import httpx

from bears.config import settings

Service = Literal["musicbrainz", "acoustid", "itunes", "deezer", "covers", "navidrome"]


@dataclass(frozen=True)
class _ServiceConfig:
    timeout_s: float = 10
    # Cover URLs (the Cover Art Archive's especially) redirect to where the image lives.
    follow_redirects: bool = False
    # MusicBrainz's API etiquette asks for a descriptive User-Agent with contact info.
    bears_user_agent: bool = False


# Every service's settings, in one place (issue 16's limiter and retry settings join them here).
_SERVICES: dict[Service, _ServiceConfig] = {
    "musicbrainz": _ServiceConfig(bears_user_agent=True),
    "acoustid": _ServiceConfig(),
    "itunes": _ServiceConfig(),
    "deezer": _ServiceConfig(),
    # Cover images are the only downloads of any size.
    "covers": _ServiceConfig(timeout_s=15, follow_redirects=True),
    "navidrome": _ServiceConfig(),
}

_transport: httpx.AsyncBaseTransport | None = None


def set_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """Send every client's requests through `transport` (tests); None restores real HTTP."""
    global _transport
    _transport = transport


def musicbrainz_user_agent() -> str:
    contact = settings.app_contact or "no-contact-configured"
    return f"Bears/0.1 ({contact})"


def client(service: Service, *, base_url: str = "") -> httpx.AsyncClient:
    """A client for `service`, to use as `async with`. `base_url` is for a service whose address
    is configured (Navidrome); the public APIs are called with full URLs."""
    config = _SERVICES[service]
    return httpx.AsyncClient(
        base_url=base_url,
        timeout=config.timeout_s,
        headers={"User-Agent": musicbrainz_user_agent()} if config.bears_user_agent else None,
        follow_redirects=config.follow_redirects,
        transport=_transport,
    )
