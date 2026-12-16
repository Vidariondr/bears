import httpx

from bears.config import settings

MUSICBRAINZ_BASE_URL = "https://musicbrainz.org/ws/2"


def _user_agent() -> str:
    # MusicBrainz's API etiquette asks for a descriptive User-Agent with contact info.
    contact = settings.app_contact or "no-contact-configured"
    return f"Bears/0.1 ({contact})"


async def lookup_recording(mbid: str) -> dict:
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": _user_agent()}) as client:
        response = await client.get(
            f"{MUSICBRAINZ_BASE_URL}/recording/{mbid}",
            params={"fmt": "json", "inc": "releases+artist-credits"},
        )
        response.raise_for_status()
        return response.json()


async def search_releases(query: str, limit: int = 10) -> dict:
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": _user_agent()}) as client:
        response = await client.get(
            f"{MUSICBRAINZ_BASE_URL}/release",
            params={"query": query, "limit": limit, "fmt": "json"},
        )
        response.raise_for_status()
        return response.json()


async def search_recordings(query: str, limit: int = 10) -> dict:
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": _user_agent()}) as client:
        response = await client.get(
            f"{MUSICBRAINZ_BASE_URL}/recording",
            params={"query": query, "limit": limit, "fmt": "json"},
        )
        response.raise_for_status()
        return response.json()
