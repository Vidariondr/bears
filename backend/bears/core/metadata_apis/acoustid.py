import httpx

from bears.config import settings

ACOUSTID_LOOKUP_URL = "https://api.acoustid.org/v2/lookup"


async def lookup_fingerprint(fingerprint: str, duration: int) -> dict:
    params = {
        "client": settings.acoustid_api_key,
        "fingerprint": fingerprint,
        "duration": str(duration),
        "meta": "recordings+releasegroups",
        "format": "json",
    }
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(ACOUSTID_LOOKUP_URL, params=params)
        response.raise_for_status()
        return response.json()
