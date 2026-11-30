"""Minimal Subsonic API client for talking to the sibling Navidrome container: authentication,
a health check, and triggering a library rescan. Expand with starred/playlist endpoints as the
tag editor and playlist-sync features need them."""

import hashlib
import secrets

import httpx

from bears.config import settings

CLIENT_NAME = "bears"
API_VERSION = "1.16.1"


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
        token = hashlib.md5((self.password + salt).encode()).hexdigest()  # noqa: S324 - required by Subsonic API
        return {
            "u": self.username,
            "t": token,
            "s": salt,
            "v": API_VERSION,
            "c": CLIENT_NAME,
            "f": "json",
        }

    async def _get(self, endpoint: str, params: dict[str, str] | None = None) -> dict:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=10) as client:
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
