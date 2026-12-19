"""Minimal Subsonic API client for talking to the sibling Navidrome container: authentication,
a health check, and triggering and watching a library rescan. Expand with starred/playlist
endpoints as the Library and playlist-sync features need them."""

import hashlib
import secrets
from dataclasses import dataclass

from bears.config import settings
from bears.core import http

CLIENT_NAME = "bears"
API_VERSION = "1.16.1"


class NavidromeError(Exception):
    """Navidrome answered, but refused the call (Subsonic status "failed", e.g. wrong
    credentials). Technical: for the log."""


@dataclass(frozen=True)
class ScanStatus:
    scanning: bool


def navidrome_configured() -> bool:
    """Whether Bears talks to a Navidrome at all: with no user name set there's no Navidrome
    whose ids a Library edit could orphan."""
    return bool(settings.navidrome_username)


class NavidromeClient:
    def __init__(
        self,
        base_url: str | None = None,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self.base_url = (base_url or settings.navidrome_url).rstrip("/")
        self.username = username or settings.navidrome_username
        self.password = password or settings.navidrome_password

    def _auth_params(self) -> dict[str, str]:
        salt = secrets.token_hex(8)
        token = hashlib.md5((self.password + salt).encode()).hexdigest()
        return {
            "u": self.username,
            "t": token,
            "s": salt,
            "v": API_VERSION,
            "c": CLIENT_NAME,
            "f": "json",
        }

    async def _get(self, endpoint: str, params: dict[str, str] | None = None) -> dict:
        async with http.client("navidrome", base_url=self.base_url) as client:
            response = await client.get(
                f"/rest/{endpoint}",
                params={**self._auth_params(), **(params or {})},
            )
            response.raise_for_status()
            return response.json()["subsonic-response"]

    async def ping(self) -> bool:
        data = await self._get("ping")
        return data.get("status") == "ok"

    async def start_scan(self) -> dict:
        return await self._get("startScan")

    async def get_scan_status(self) -> ScanStatus:
        """Whether Navidrome is scanning its library right now (Subsonic `getScanStatus`)."""
        data = await self._get("getScanStatus")
        if data.get("status") != "ok":
            raise NavidromeError(f"getScanStatus refused: {data.get('error')}")
        return ScanStatus(scanning=bool(data["scanStatus"]["scanning"]))
