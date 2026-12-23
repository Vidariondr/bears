"""AcoustID: fingerprint a file with fpcalc and look the fingerprint up (key from
`settings.acoustid_api_key`)."""

from pathlib import Path

import acoustid

from bears.config import settings
from bears.core import http

ACOUSTID_LOOKUP_URL = "https://api.acoustid.org/v2/lookup"


async def lookup_fingerprint(fingerprint: str, duration: int) -> dict:
    params = {
        "client": settings.acoustid_api_key,
        "fingerprint": fingerprint,
        "duration": str(duration),
        # AcoustID splits meta on spaces; httpx sends a space as "+" but a literal "+" as "%2B".
        "meta": "recordings releasegroups",
        "format": "json",
    }
    async with http.client("acoustid") as client:
        response = await client.get(ACOUSTID_LOOKUP_URL, params=params)
        response.raise_for_status()
        return response.json()


def fingerprint_file(path: Path) -> tuple[int, str]:
    """The file's duration (whole seconds) and chromaprint fingerprint, from fpcalc. Blocking:
    run it off the event loop."""
    duration, fingerprint = acoustid.fingerprint_file(str(path))
    if isinstance(fingerprint, bytes):
        fingerprint = fingerprint.decode("ascii")
    return int(duration), fingerprint
