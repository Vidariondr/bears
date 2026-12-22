"""slskd (the Soulseek client in the sibling container), through its REST API under `/api/v0`.
The address and API key come from `BEARS_SLSKD_URL` / `BEARS_SLSKD_API_KEY`; `bears.core.http`'s
`slskd` entry adds both to every call."""

import logging
from dataclasses import dataclass
from typing import Literal

import httpx

from bears.config import settings
from bears.core import http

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
    # What the Settings page shows, in plain words.
    message: str


async def slskd_status() -> SlskdStatus:
    """Whether Bears can reach slskd and slskd is logged in to Soulseek."""
    url = settings.slskd_url
    if not url:
        return SlskdStatus(
            "not_configured", "No slskd address is set, so Soulseek isn't used (BEARS_SLSKD_URL)."
        )
    try:
        server = await get_server_state()
    except httpx.HTTPStatusError as exc:
        log.warning("slskd status check failed: %s", http.describe_error(exc))
        if exc.response.status_code == 401:
            return SlskdStatus(
                "key_refused",
                f"slskd at {url} turned down Bears' API key: BEARS_SLSKD_API_KEY has to match "
                "slskd's SLSKD_API_KEY.",
            )
        return SlskdStatus("unreachable", f"slskd isn't reachable at {url}.")
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("slskd status check failed: %s", http.describe_error(exc))
        return SlskdStatus("unreachable", f"slskd isn't reachable at {url}.")
    if server.get("isLoggedIn"):
        return SlskdStatus("connected", "Connected to Soulseek.")
    return SlskdStatus("logged_out", "slskd is running but not logged in to Soulseek.")
