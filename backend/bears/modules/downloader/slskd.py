"""slskd (the Soulseek client in the sibling container), through its REST API under `/api/v0`.
The address and API key come from `BEARS_SLSKD_URL` / `BEARS_SLSKD_API_KEY`; `bears.core.http`'s
`slskd` entry adds both to every call."""

import asyncio
import logging
from dataclasses import dataclass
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
    `search_responses.json`)."""
    async with http.client("slskd") as client:
        response = await client.get(f"/api/v0/searches/{search_id}/responses")
        response.raise_for_status()
        return response.json()


async def delete_search(search_id: str) -> None:
    """`DELETE /api/v0/searches/{id}`: slskd keeps every search until it's deleted."""
    async with http.client("slskd") as client:
        response = await client.delete(f"/api/v0/searches/{search_id}")
        if response.status_code != 404:
            response.raise_for_status()


class EnqueueFailed(Exception):
    """slskd turned the download down (the peer is offline, ...); details are in the log."""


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
    peer, `EnqueueFailed` when slskd turned it down any other way."""
    body = {
        "username": username,
        "files": [{"filename": filename, "size": size}],
        "options": {"destination": destination},
    }
    response = await _post_in_turn(_enqueue_turn, "/api/v0/transfers/downloads/batches", body)
    if response.status_code == 404 or response.status_code >= 500:
        # A peer that's offline: 404 with slskd's message as the body ("User X appears to be
        # offline"); other troubles reaching the peer: 500.
        log.info("slskd didn't queue %s from %s: %s", filename, username, response.text[:200])
        raise EnqueueFailed(username)
    response.raise_for_status()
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
        raise EnqueueFailed(username)
    return transfers[0]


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
