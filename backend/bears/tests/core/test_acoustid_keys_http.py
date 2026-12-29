"""AcoustID's keys, as the user sees them: Bears sends its own application key and the user's
user key with every lookup, and the importer's status and the downloader's connection both say
whether AcoustID is off (no user key), on, or refusing one of the keys. The refusal is the
latest lookup's, made here through the core client on `http_wire`."""

import httpx
import pytest

from bears.config import settings
from bears.core.metadata_apis import acoustid
from bears.main import app

LOOKUP = "https://api.acoustid.org/v2/lookup"


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def user_key(monkeypatch):
    monkeypatch.setattr(settings, "acoustid_user_key", "testuserkey")


async def _reported(client) -> list[dict]:
    """AcoustID's state, message and detail, as the importer's status and the downloader's
    connection give them."""
    importer = (await client.get("/api/importer/status")).json()["acoustid"]
    downloader = (await client.get("/api/downloader/connection")).json()["verification"]
    return [importer, downloader]


def _error(code: int, status: int = 400):
    message = {3: "invalid fingerprint", 4: "invalid API key", 6: "invalid user API key"}
    body = {"status": "error", "error": {"code": code, "message": message.get(code, "error")}}
    return lambda _request: httpx.Response(status, json=body)


async def _lookup_fails(error: type[Exception] = acoustid.KeyRefused) -> None:
    with pytest.raises(error):
        await acoustid.lookup_fingerprint("AQAAfake", 228)


def _names_nothing_internal(message: str) -> bool:
    """The shown message keeps the service and setting names out (CODING_STANDARDS.md "User-facing
    copy"): they're in `detail`, the page's tooltip."""
    return "AcoustID" not in message and "BEARS_" not in message


async def test_without_a_user_key_acoustid_is_off_and_says_how_to_set_one(client):
    for reported in await _reported(client):
        assert reported["state"] == "off"
        assert _names_nothing_internal(reported["message"])
        assert "BEARS_ACOUSTID_USER_KEY" in reported["detail"]
        assert "acoustid.org/api-key" in reported["detail"]


ON = {"state": "on", "message": None, "detail": None}


async def test_with_a_user_key_acoustid_is_on_with_nothing_to_show(client, user_key):
    assert await _reported(client) == [ON] * 2


@pytest.mark.parametrize(
    "reply",
    [_error(21, 400), _error(21, 401), _error(6)],
    ids=["user key required at 400", "user key required at 401", "invalid user key"],
)
async def test_a_refused_user_key_is_reported_until_a_lookup_goes_through(
    client, user_key, http_wire, reply
):
    http_wire.respond(reply)
    await _lookup_fails()

    for reported in await _reported(client):
        assert reported["state"] == "user_key_refused"
        assert _names_nothing_internal(reported["message"])
        assert "BEARS_ACOUSTID_USER_KEY" in reported["detail"]

    http_wire.respond({"status": "ok", "results": []})
    await acoustid.lookup_fingerprint("AQAAfake", 228)

    assert await _reported(client) == [ON] * 2


async def test_a_refused_application_key_is_reported_as_bears_problem(client, user_key, http_wire):
    http_wire.respond(_error(4))
    await _lookup_fails()

    for reported in await _reported(client):
        assert reported["state"] == "app_key_refused"
        assert _names_nothing_internal(reported["message"])
        assert "report it" in reported["message"]
        assert "application key" in reported["detail"]


@pytest.mark.parametrize(
    "reply,error",
    [
        (_error(14, 503), httpx.HTTPStatusError),  # rate limit
        (_error(3), httpx.HTTPStatusError),  # invalid fingerprint
        (_error(14, 200), acoustid.LookupFailed),  # an error answered with 200
        (lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=request)),
         httpx.ReadTimeout),
    ],
    ids=["rate limit", "invalid fingerprint", "error at 200", "timeout"],
)  # fmt: skip
async def test_other_failures_leave_the_key_state_as_it_was(
    client, user_key, http_wire, reply, error
):
    http_wire.respond(_error(6))
    await _lookup_fails()

    http_wire.respond(reply)
    await _lookup_fails(error)

    assert [r["state"] for r in await _reported(client)] == ["user_key_refused"] * 2
