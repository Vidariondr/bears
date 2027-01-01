"""slskd (the Soulseek client in the sibling container), through its REST API under `/api/v0`.
The address and API key come from `BEARS_SLSKD_URL` / `BEARS_SLSKD_API_KEY`; `bears.core.http`'s
`slskd` entry adds both to every call."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from urllib.parse import quote

import httpx

from bears.config import settings
from bears.core import http
from bears.modules.downloader import clock

log = logging.getLogger(__name__)

SlskdState = Literal["not_configured", "unreachable", "key_refused", "logged_out", "connected"]


async def get_server_state() -> dict:
    """slskd's connection to the Soulseek server: `GET /api/v0/server` ->
    `{"state", "isConnected", "isLoggedIn", ...}` (recorded: `fixtures/http/slskd/`)."""
    async with http.client("slskd") as client:
        response = await client.get("/api/v0/server")
        response.raise_for_status()
        return response.json()


@dataclass(frozen=True)
class SlskdStatus:
    state: SlskdState
    # What the Settings page shows, in plain words (no service or setting names).
    message: str
    # How to fix it, naming slskd and the settings involved: the Settings page's tooltip.
    detail: str | None = None


async def slskd_status() -> SlskdStatus:
    """Whether Bears can reach slskd and slskd is logged in to Soulseek."""
    url = settings.slskd_url
    if not url:
        return SlskdStatus(
            "not_configured",
            "Soulseek isn't set up, so downloads don't use it.",
            "No slskd address is set: BEARS_SLSKD_URL.",
        )
    unreachable = SlskdStatus(
        "unreachable", "Can't reach the Soulseek client.", f"slskd isn't reachable at {url}."
    )
    try:
        server = await get_server_state()
    except httpx.HTTPStatusError as exc:
        log.warning("slskd status check failed: %s", http.describe_error(exc))
        if exc.response.status_code == 401:
            return SlskdStatus(
                "key_refused",
                "The Soulseek client turned Bears away: their keys don't match.",
                f"slskd at {url} turned down Bears' API key: BEARS_SLSKD_API_KEY has to match "
                "one of slskd's API keys (web.authentication.api_keys).",
            )
        return unreachable
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("slskd status check failed: %s", http.describe_error(exc))
        return unreachable
    if server.get("isLoggedIn"):
        return SlskdStatus("connected", "Connected to Soulseek.")
    return SlskdStatus(
        "logged_out",
        "The Soulseek client is running but isn't logged in to Soulseek.",
        "slskd isn't logged in: check the Soulseek username and password in your slskd's settings.",
    )


async def logged_in() -> bool:
    """Whether slskd answers and is logged in to Soulseek (`slskd_status`)."""
    return (await slskd_status()).state == "connected"


# --- slskd trouble ----------------------------------------------------------------------------
# slskd can't be reached, doesn't answer in time, or isn't logged in to Soulseek (GLOSSARY.md):
# nothing to do with any peer or file, so it's never counted against one. The Soulseek step
# waits it out briefly (`TroubleWait`), then carries on where it was or gives Soulseek up.

# How often slskd's server state is checked during a wait, and how long slskd trouble is waited
# out at most (from the first failed call until a call answers again).
_TROUBLE_CHECK_S = 5.0
_TROUBLE_WAIT_S = 60.0


class SlskdTrouble(Exception):
    """A call failed because of slskd itself (it can't be reached, didn't answer in time, or
    isn't logged in to Soulseek), not because of a peer; details are in the log."""


class OutOfReach(Exception):
    """slskd was still in trouble at the end of the wait (`TroubleWait`): Soulseek is out of
    reach for now."""


class TroubleWait:
    """Waiting out one stretch of slskd trouble: `wait()` after each failed call, `over()` once
    a call answers. The stretch gets `_TROUBLE_WAIT_S` in all, however many calls fail in it, so
    a slskd that answers the state check but keeps failing the call can't hold the step for
    good. `on_check` runs before each check and may raise (the request's cancellation check)."""

    def __init__(self, on_check: Callable[[], Awaitable[None]] | None = None) -> None:
        self._on_check = on_check
        self._began: datetime | None = None
        self._waited = 0.0  # the checks' pauses, in seconds

    def _spent(self) -> float:
        assert self._began is not None
        # The pauses, or the time gone by when the failed calls and checks took longer.
        return max(self._waited, (clock.now() - self._began).total_seconds())

    async def wait(self) -> None:
        """Check slskd's server state every `_TROUBLE_CHECK_S` until it's reachable and logged
        in; raises `OutOfReach` when it still isn't once the stretch has had `_TROUBLE_WAIT_S`."""
        if self._began is None:
            self._began = clock.now()
            log.info("slskd trouble: waiting up to %d s for slskd", _TROUBLE_WAIT_S)
        while self._spent() < _TROUBLE_WAIT_S:
            await clock.sleep(_TROUBLE_CHECK_S)
            self._waited += _TROUBLE_CHECK_S
            if self._on_check is not None:
                await self._on_check()
            if await logged_in():
                return
        log.warning("slskd trouble: slskd still isn't there after %d s", _TROUBLE_WAIT_S)
        raise OutOfReach

    def over(self) -> None:
        """A call answered: the next trouble is a new stretch, with the whole wait again."""
        self._began = None
        self._waited = 0.0


# --- Searching and transferring ---------------------------------------------------------------
# slskd runs one search POST and one enqueue POST at a time and answers 429 ("Only one concurrent
# operation is permitted") to another one meanwhile, so Bears' own calls take turns here, and a
# 429 from someone else's call (slskd's web UI) is waited out a few times.

_search_turn = asyncio.Lock()
_enqueue_turn = asyncio.Lock()
_BUSY_RETRIES = 5
_BUSY_WAIT_S = 1.0
# Searching and enqueueing can take slskd a while (it waits on the Soulseek server and the peer).
_SLOW_TIMEOUT_S = 30


async def _post_in_turn(turn: asyncio.Lock, path: str, body: dict) -> httpx.Response:
    async with turn:
        for _ in range(_BUSY_RETRIES):
            async with http.client("slskd") as client:
                response = await client.post(path, json=body, timeout=_SLOW_TIMEOUT_S)
            if response.status_code != 429:
                return response
            await clock.sleep(_BUSY_WAIT_S)
        async with http.client("slskd") as client:
            return await client.post(path, json=body, timeout=_SLOW_TIMEOUT_S)


async def start_search(text: str) -> dict:
    """Start a Soulseek search: `POST /api/v0/searches` -> the search, with its `id`, `state` and
    `isComplete` (recorded: `search_started.json`)."""
    response = await _post_in_turn(_search_turn, "/api/v0/searches", {"searchText": text})
    response.raise_for_status()
    return response.json()


async def get_search(search_id: str) -> dict:
    """`GET /api/v0/searches/{id}`: `isComplete` turns true once slskd stops collecting
    responses (recorded: `search_complete.json`)."""
    async with http.client("slskd") as client:
        response = await client.get(f"/api/v0/searches/{search_id}")
        response.raise_for_status()
        return response.json()


async def search_responses(search_id: str) -> list[dict]:
    """`GET /api/v0/searches/{id}/responses`: one response per peer, `{username, files[],
    hasFreeUploadSlot, uploadSpeed, queueLength, ...}`, each file `{filename (the peer's full
    path, backslashes), size, extension (may be empty), length?, bitRate?, bitDepth?,
    sampleRate?, isVariableBitRate?}`; missing fields are left out (recorded:
    `search_responses.json`). About 250 peers' file lists can take slskd a while: the slow
    timeout, and one more go after a timeout."""
    path = f"/api/v0/searches/{search_id}/responses"
    async with http.client("slskd") as client:
        try:
            response = await client.get(path, timeout=_SLOW_TIMEOUT_S)
        except httpx.TimeoutException as exc:
            log.warning("slskd's search responses again: %s", http.describe_error(exc))
            response = await client.get(path, timeout=_SLOW_TIMEOUT_S)
        response.raise_for_status()
        return response.json()


async def delete_search(search_id: str) -> None:
    """`DELETE /api/v0/searches/{id}`: slskd keeps every search until it's deleted."""
    async with http.client("slskd") as client:
        response = await client.delete(f"/api/v0/searches/{search_id}")
        if response.status_code != 404:
            response.raise_for_status()


class EnqueueFailed(Exception):
    """slskd turned the download down: the peer is offline (404 "User X appears to be
    offline"), or slskd answered with no transfer; details are in the log. The subclasses are
    the other ways a peer can't be asked."""


class PeerDidntAnswer(EnqueueFailed):
    """slskd couldn't reach the peer in time: 500 "The wait timed out after 5000 milliseconds"
    (seen for real, issue #31's triage). The same peer often accepts when asked again."""


class PeerUnreachable(EnqueueFailed):
    """slskd answered with any other error while it's logged in: something between slskd and
    the peer."""


# slskd's 500 reply when the peer didn't answer it in time.
_PEER_TIMED_OUT = "The wait timed out after"


class AlreadyInProgress(Exception):
    """slskd already has an open transfer of this file from this peer and leaves it running: it
    answers another ask with no transfer and a `"Skipped: Already in progress"` failure
    (recorded: `enqueue_already_in_progress.json`)."""


async def enqueue_download(username: str, filename: str, size: int, destination: str) -> dict:
    """Ask `username` for one file, finished into `<downloads folder>/<destination>/<file name>`:
    `POST /api/v0/transfers/downloads/batches` -> 201 `{"batch": {"transfers": [transfer]},
    "failures": [{"filename", "message"}]}` (recorded: `enqueue_batch.json`). slskd's transfer
    replies don't say where a finished file went, hence a folder of its own per download. Returns
    the transfer; raises `AlreadyInProgress` when slskd already has the file on its way from that
    peer, `PeerDidntAnswer` when slskd couldn't reach the peer in time, `PeerUnreachable` for
    any other error reply, `EnqueueFailed` when slskd turned it down any other way (the peer is
    offline, or no transfer), and `SlskdTrouble` instead of any of those three
    when slskd's server state then says it can't be reached or isn't logged in (slskd 0.26.2
    answers 500 "The server connection must be connected and logged in to fetch user endpoint
    (currently: Disconnected)", recorded: `enqueue_refused_logged_out.json`)."""
    body = {
        "username": username,
        "files": [{"filename": filename, "size": size}],
        "options": {"destination": destination},
    }
    try:
        response = await _post_in_turn(_enqueue_turn, "/api/v0/transfers/downloads/batches", body)
    except httpx.HTTPError as exc:
        log.warning("slskd didn't queue %s from %s: %s", filename, username,
                    http.describe_error(exc))  # fmt: skip
        raise await _refused(username) from exc
    if response.is_error:
        # A peer that's offline: 404 with slskd's message as the body ("User X appears to be
        # offline"); other troubles reaching the peer, or slskd's own: 500.
        log.info("slskd didn't queue %s from %s: %s %s", filename, username,
                 response.status_code, response.text[:200])  # fmt: skip
        if response.status_code == 404:
            failed = EnqueueFailed
        elif response.status_code == 500 and _PEER_TIMED_OUT in response.text:
            failed = PeerDidntAnswer
        else:
            failed = PeerUnreachable
        raise await _refused(username, failed)
    reply = response.json()
    transfers = (reply.get("batch") or {}).get("transfers") or []
    if not transfers:
        failures = reply.get("failures") or []
        log.info("slskd didn't queue %s from %s: %s", filename, username, failures)
        if any(
            f.get("filename") == filename and "Already in progress" in (f.get("message") or "")
            for f in failures
        ):
            raise AlreadyInProgress(username)
        raise await _refused(username)
    return transfers[0]


async def _refused(username: str, failed: type[EnqueueFailed] = EnqueueFailed) -> Exception:
    """What a turned-down enqueue raises: slskd trouble when slskd isn't logged in or can't be
    reached now, else the peer's failure (`failed`)."""
    if await logged_in():
        return failed(username)
    return SlskdTrouble(username)


def _peer_path(username: str) -> str:
    """A peer's downloads' path, the name quoted: a Soulseek user name is whatever its owner
    typed, and a `/`, `?` or `#` in it would otherwise point the call at another slskd endpoint."""
    return f"/api/v0/transfers/downloads/{quote(username, safe='')}"


def _transfer_path(username: str, transfer_id: str) -> str:
    """A transfer's path, its parts quoted (see `_peer_path`)."""
    return f"{_peer_path(username)}/{quote(transfer_id, safe='')}"


async def peer_downloads(username: str) -> list[dict]:
    """Every transfer slskd holds from `username`: `GET /api/v0/transfers/downloads/{username}`
    -> `{"username", "directories": [{"directory", "files": [transfer]}]}`, 404 when there are
    none (recorded: `peer_downloads.json`). A transfer is `get_transfer`'s reply: `filename` is
    the peer's path, and nothing says where it finishes locally."""
    async with http.client("slskd") as client:
        response = await client.get(_peer_path(username))
        if response.status_code == 404:
            return []
        response.raise_for_status()
        reply = response.json()
    return [
        transfer
        for directory in reply.get("directories") or []
        for transfer in directory.get("files") or []
    ]


async def get_transfer(username: str, transfer_id: str) -> dict | None:
    """`GET /api/v0/transfers/downloads/{username}/{id}` -> `{state, size, bytesTransferred,
    averageSpeed (bytes/s), percentComplete, exception?, ...}`; None when slskd doesn't know it
    (recorded: `transfer_*.json`). `state` is slskd's flags as text: `"Requested"`,
    `"Queued, Remotely"`, `"Initializing"`, `"InProgress"`, `"Completed, Succeeded"`,
    `"Completed, Aborted"` (or `Cancelled`, `TimedOut`, `Errored`, `Rejected`)."""
    async with http.client("slskd") as client:
        response = await client.get(_transfer_path(username, transfer_id))
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()


async def cancel_transfer(username: str, transfer_id: str) -> None:
    """Stop a download and drop it from slskd's list: `DELETE
    /api/v0/transfers/downloads/{username}/{id}?remove=true` (404 when it's already gone)."""
    async with http.client("slskd") as client:
        response = await client.delete(
            _transfer_path(username, transfer_id), params={"remove": "true"}
        )
        if response.status_code != 404:
            response.raise_for_status()
