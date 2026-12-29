"""HTTP seam: what Bears refuses from a browser on someone else's page (launch slice 03):
a Host that isn't Bears' (DNS rebinding), a cross-site non-GET (CSRF), and the security headers
on every response, and the Host allowlist for a websocket too."""

import httpx
import pytest
from starlette.applications import Starlette
from starlette.routing import WebSocketRoute
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from bears.config import settings
from bears.core.request_guard import RequestGuard
from bears.main import app


async def _send(method: str, path: str, host: str, headers: dict[str, str] | None = None):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=f"http://{host}") as client:
        return await client.request(method, path, headers=headers)


async def test_a_rebound_name_gets_400(monkeypatch):
    monkeypatch.setattr(settings, "allowed_hosts", "")

    response = await _send("GET", "/healthz", "evil.example:8000")

    assert response.status_code == 400


@pytest.mark.parametrize(
    "host", ["localhost:8000", "LOCALHOST", "127.0.0.1:8000", "192.168.1.20", "[::1]:8000"]
)
async def test_localhost_and_any_ip_literal_are_allowed(monkeypatch, host):
    monkeypatch.setattr(settings, "allowed_hosts", "")

    assert (await _send("GET", "/healthz", host)).status_code == 200


async def test_a_name_in_allowed_hosts_is_allowed_ignoring_case_and_port(monkeypatch):
    monkeypatch.setattr(settings, "allowed_hosts", "music.example.org, Bears.Example.org")

    assert (await _send("GET", "/healthz", "bears.example.org:443")).status_code == 200
    assert (await _send("GET", "/healthz", "MUSIC.example.org")).status_code == 200


async def test_allowed_hosts_has_no_wildcard(monkeypatch):
    monkeypatch.setattr(settings, "allowed_hosts", "*, .example.org, example.org")

    assert (await _send("GET", "/healthz", "bears.example.org")).status_code == 400
    assert (await _send("GET", "/healthz", "anything.test")).status_code == 400


# A bodiless POST, the kind a <form> or `no-cors` fetch on another site can send, to no route:
# the guard answers before routing, so a 404 means it let the POST through (and nothing ran).
POST = "/api/no-such-route"


async def test_a_cross_site_post_with_origin_gets_403():
    response = await _send("POST", POST, "localhost:8000", {"Origin": "https://evil.example"})

    assert response.status_code == 403


async def test_a_cross_site_post_without_origin_gets_403():
    response = await _send("POST", POST, "localhost:8000", {"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403


@pytest.mark.parametrize(
    "origin", ["http://localhost:8000", "http://127.0.0.1:8000", "null", "http://localhost:5173"]
)
async def test_an_origin_on_another_host_or_port_is_cross_site(origin):
    host = "localhost:5173" if origin == "http://127.0.0.1:8000" else "127.0.0.1:8000"
    response = await _send("POST", POST, host, {"Origin": origin})

    assert response.status_code == 403


async def test_a_same_origin_post_goes_through():
    response = await _send("POST", POST, "localhost:8000", {"Origin": "http://localhost:8000"})

    assert response.status_code == 404


async def test_a_same_origin_post_behind_a_tls_proxy_goes_through(monkeypatch):
    # The proxy passes Host on and talks plain HTTP to Bears: only the browser saw https.
    monkeypatch.setattr(settings, "allowed_hosts", "bears.example.org")
    response = await _send(
        "POST", POST, "bears.example.org", {"Origin": "https://bears.example.org"}
    )

    assert response.status_code == 404


async def test_sec_fetch_site_same_origin_without_origin_goes_through():
    response = await _send("POST", POST, "localhost:8000", {"Sec-Fetch-Site": "same-origin"})

    assert response.status_code == 404


async def test_a_post_from_outside_a_browser_goes_through():
    # curl, scripts, the smoke check: no Origin and no Sec-Fetch-Site, so no page sent it.
    assert (await _send("POST", POST, "localhost:8000")).status_code == 404


async def test_a_cross_site_get_is_left_alone():
    response = await _send("GET", "/healthz", "localhost:8000", {"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 200


SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "content-security-policy": "frame-ancestors 'none'",
    "x-frame-options": "DENY",
    "referrer-policy": "same-origin",
}


@pytest.mark.parametrize(
    ("method", "path", "host", "headers"),
    [
        ("GET", "/healthz", "localhost:8000", {}),
        ("GET", "/api/no-such-route", "localhost:8000", {}),
        ("GET", "/healthz", "evil.example", {}),  # refused
        ("POST", POST, "localhost:8000", {"Origin": "https://evil.example"}),  # refused
    ],
)
async def test_every_response_has_the_security_headers(method, path, host, headers):
    response = await _send(method, path, host, headers)

    for name, value in SECURITY_HEADERS.items():
        assert response.headers.get_list(name) == [value], name


def _websocket_app():
    """A bare websocket route behind the guard: Bears has none yet, but a future one is covered."""

    async def echo(websocket):
        await websocket.accept()
        await websocket.send_text("hello")
        await websocket.close()

    return RequestGuard(Starlette(routes=[WebSocketRoute("/ws", echo)]))


@pytest.mark.parametrize("host,allowed", [("evil.example", False), ("127.0.0.1:8000", True)])
def test_a_websocket_gets_the_same_host_allowlist(monkeypatch, host, allowed):
    monkeypatch.setattr(settings, "allowed_hosts", "")
    client = TestClient(_websocket_app())

    if allowed:
        with client.websocket_connect(f"ws://{host}/ws") as websocket:
            assert websocket.receive_text() == "hello"
    else:
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(f"ws://{host}/ws"):
            pass
