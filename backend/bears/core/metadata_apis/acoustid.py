import httpx

from bears.config import settings

ACOUSTID_LOOKUP_URL = "https://api.acoustid.org/v2/lookup"


async def lookup_fingerprint(
    fingerprint: str, duration: int, *, transport: httpx.AsyncBaseTransport | None = None
) -> dict:
    params = {
        "client": settings.acoustid_api_key,
        "fingerprint": fingerprint,
        "duration": str(duration),
        # AcoustID splits meta on spaces; httpx sends a space as "+" but a literal "+" as "%2B".
        "meta": "recordings releasegroups",
        "format": "json",
    }
    async with httpx.AsyncClient(timeout=10, transport=transport) as client:
        response = await client.get(ACOUSTID_LOOKUP_URL, params=params)
        response.raise_for_status()
        return response.json()
