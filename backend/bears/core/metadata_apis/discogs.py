"""Discogs' API. Every call needs a personal access token (`settings.discogs_token`), search
included; without one Discogs answers 401, so callers skip Discogs when no token is set."""

import re
from typing import Any

from bears.config import settings
from bears.core import http

DISCOGS_BASE_URL = "https://api.discogs.com"
DISCOGS_SITE_URL = "https://www.discogs.com"


async def _get(path: str, params: dict[str, Any] | None = None) -> dict:
    """A GET against the API with the token. The token goes in a header, never the URL, so it
    can't reach a log line (`http.describe_error` logs the host and path)."""
    headers = {"Authorization": f"Discogs token={settings.discogs_token}"}
    async with http.client("discogs") as client:
        response = await client.get(f"{DISCOGS_BASE_URL}{path}", params=params, headers=headers)
        response.raise_for_status()
        return response.json()


async def search_releases(query: str, per_page: int) -> dict:
    """A database search for releases: `results`, each with `title` ("Artist - Album"),
    `cover_image` (full size, or a placeholder `spacer.gif` when the release has no image) and
    `thumb` (150px, empty when there is no image)."""
    return await _get("/database/search", {"q": query, "type": "release", "per_page": per_page})


def release_page_url(uri: str | None) -> str | None:
    """A search result's `uri` ("/release/16228828-Defiance-...") as the release's page on
    discogs.com; None without one. Discogs' terms want its data credited with a link there."""
    if not uri or not uri.startswith("/"):
        return None
    return f"{DISCOGS_SITE_URL}{uri}"


def is_placeholder_image(url: str) -> bool:
    """Whether an image URL is Discogs' stand-in for a release with no image (a 1px
    `.../images/spacer.gif`, seen 2026-12-20)."""
    return url.rsplit("/", 1)[-1] == "spacer.gif"


# Discogs numbers artists who share a name: "Defiance (10)".
_DISAMBIGUATION = re.compile(r" \(\d+\)$")


def split_title(title: str) -> tuple[str | None, str | None]:
    """A search result's `title`, "Artist - Album", as (artist, album), the artist without
    Discogs' disambiguation number. A title without the separator is all album."""
    artist, sep, album = title.partition(" - ")
    if not sep:
        return None, title or None
    return _DISAMBIGUATION.sub("", artist) or None, album or None
