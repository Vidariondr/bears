"""What Bears refuses from a browser on someone else's page, in front of every route: Bears has
no login, so a page elsewhere must not reach it through the user's browser.

- DNS rebinding: a `Host` that isn't an IP literal, `localhost` or a name in
  `BEARS_ALLOWED_HOSTS` gets 400 (a websocket handshake: 403). Rebinding needs a domain name,
  so the default closes it.
- CSRF: a non-GET whose `Origin` (or, without one, `Sec-Fetch-Site`) isn't same-origin gets 403,
  bodiless POSTs included. A request with neither header didn't come from a page (curl, a script).
- Security headers on every response, refusals included; one a route already set is kept.

Same-origin compares the `Origin`'s host and port with `Host`, not its scheme: behind a TLS
proxy the browser saw https and Bears sees http. A reverse proxy must pass `Host` on."""

import functools
import ipaddress
import json
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bears.config import settings

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DEFAULT_PORTS = {"http": 80, "https": 443}


def _split_host(host: str) -> tuple[str, int | None] | None:
    """`name[:port]` or `[v6][:port]` as (lowercase name without brackets, port); None if
    malformed."""
    try:
        parts = urlsplit(f"//{host}")
        return (parts.hostname or "", parts.port) if parts.hostname else None
    except ValueError:
        return None


def _is_ip(name: str) -> bool:
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return False
    return True


@functools.cache
def _allowed_names(text: str) -> frozenset[str]:
    """`BEARS_ALLOWED_HOSTS`' names, lowercase; cached by the text (read on every request, and
    tests change the setting in place)."""
    return frozenset(entry.strip().lower() for entry in text.split(",")) - {""}


def host_allowed(host: str) -> bool:
    split = _split_host(host)
    if split is None:
        return False
    name = split[0]
    return _is_ip(name) or name == "localhost" or name in _allowed_names(settings.allowed_hosts)


def _same_origin(origin: str, host: str) -> bool:
    try:
        parts = urlsplit(origin)
        origin_port = parts.port or DEFAULT_PORTS.get(parts.scheme)
    except ValueError:
        return False
    split = _split_host(host)
    if not parts.hostname or split is None:
        return False
    name, port = split
    return parts.hostname == name and (port or DEFAULT_PORTS.get(parts.scheme)) == origin_port


def cross_site(method: str, headers: Headers) -> bool:
    if method in SAFE_METHODS:
        return False
    origin = headers.get("origin")
    if origin is not None:
        return not _same_origin(origin, headers.get("host", ""))
    fetch_site = headers.get("sec-fetch-site")
    return fetch_site is not None and fetch_site != "same-origin"


class RequestGuard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            # A websocket is DNS-rebindable too: the same Host allowlist, refused before accept
            # (the server answers the handshake 403).
            if host_allowed(Headers(scope=scope).get("host", "")):
                await self.app(scope, receive, send)
            else:
                await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    if name not in headers:
                        headers[name] = value
            await send(message)

        headers = Headers(scope=scope)
        if not host_allowed(headers.get("host", "")):
            detail = (
                "Bears doesn't answer to this address. To reach it by this name, add the name "
                "to BEARS_ALLOWED_HOSTS."
            )
            await _refuse(send_with_headers, 400, detail)
        elif cross_site(scope["method"], headers):
            await _refuse(send_with_headers, 403, "Bears only takes changes from its own pages.")
        else:
            await self.app(scope, receive, send_with_headers)


async def _refuse(send: Send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
