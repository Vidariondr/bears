"""The Downloader's connection status over HTTP (the Settings page's Downloader section): whether
slskd is reachable and logged in to Soulseek, and whether an AcoustID key is set."""

import httpx
import pytest

from bears.config import settings
from bears.main import app
from bears.tests.http_wire import recorded

FAKE_SLSKD_URL = "http://slskd:5030"
API_KEY = "test-slskd-key-0123456789"  # gitleaks:allow (made up)


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def slskd_configured(monkeypatch):
    monkeypatch.setattr(settings, "slskd_url", FAKE_SLSKD_URL)
    monkeypatch.setattr(settings, "slskd_api_key", API_KEY)


def _slskd_answers(server_state: dict | None = None, status: int = 200):
    def handle(request: httpx.Request) -> httpx.Response:
        assert (request.method, request.url.path) == ("GET", "/api/v0/server")
        return httpx.Response(status, json=server_state)

    return handle


async def test_logged_in_slskd_reads_connected(client, http_wire, slskd_configured):
    # The recorded reply is from a slskd with no Soulseek account; a logged-in one sets the flags
    # (slskd 0.26.2's ServerState: `state` is the Soulseek client's flags, e.g. this string).
    logged_in = {
        **recorded("slskd/server_logged_out"),
        "state": "Connected, LoggedIn",
        "isConnected": True,
        "isLoggedIn": True,
    }
    http_wire.respond(_slskd_answers(logged_in))

    response = await client.get("/api/downloader/connection")

    assert response.status_code == 200
    body = response.json()
    assert body["slskd"] == "connected"
    assert body["message"] == "Connected to Soulseek."
    assert body["detail"] is None
    request = http_wire.request
    assert str(request.url) == f"{FAKE_SLSKD_URL}/api/v0/server"
    assert request.headers["X-API-Key"] == API_KEY


async def test_running_but_logged_out(client, http_wire, slskd_configured):
    http_wire.respond(_slskd_answers(recorded("slskd/server_logged_out")))

    body = (await client.get("/api/downloader/connection")).json()

    assert body["slskd"] == "logged_out"
    assert body["message"] == "The Soulseek client is running but isn't logged in to Soulseek."
    # Bears no longer runs slskd, so the fix is in the user's own slskd, not Bears' .env.
    assert "SOULSEEK_" not in body["detail"]
    assert "slskd" in body["detail"] and "Soulseek" in body["detail"]


async def test_unreachable_slskd_names_its_address(client, http_wire, slskd_configured):
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    http_wire.respond(refuse)

    body = (await client.get("/api/downloader/connection")).json()

    assert body["slskd"] == "unreachable"
    assert body["message"] == "Can't reach the Soulseek client."
    assert body["detail"] == f"slskd isn't reachable at {FAKE_SLSKD_URL}."


async def test_wrong_api_key_says_so(client, http_wire, slskd_configured):
    # A real slskd 0.26.2 answers a missing or wrong key with 401 and an empty body.
    http_wire.respond(lambda request: httpx.Response(401))

    body = (await client.get("/api/downloader/connection")).json()

    assert body["slskd"] == "key_refused"
    assert body["message"] == "The Soulseek client turned Bears away: their keys don't match."
    assert "BEARS_SLSKD_API_KEY" in body["detail"]


async def test_no_slskd_url_configured_asks_nothing(client, http_wire):
    body = (await client.get("/api/downloader/connection")).json()

    assert body["slskd"] == "not_configured"
    assert body["message"] == "Soulseek isn't set up, so downloads don't use it."
    assert "BEARS_SLSKD_URL" in body["detail"]
    assert http_wire.requests == []


async def test_verification_follows_the_acoustid_key(client, monkeypatch):
    body = (await client.get("/api/downloader/connection")).json()
    assert body["verification"]["state"] == "off"

    monkeypatch.setattr(settings, "acoustid_user_key", "testkey")

    body = (await client.get("/api/downloader/connection")).json()
    assert body["verification"]["state"] == "on"
