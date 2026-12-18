from bears.core import http

MUSICBRAINZ_BASE_URL = "https://musicbrainz.org/ws/2"


async def lookup_recording(mbid: str) -> dict:
    async with http.client("musicbrainz") as client:
        response = await client.get(
            f"{MUSICBRAINZ_BASE_URL}/recording/{mbid}",
            params={"fmt": "json", "inc": "releases+artist-credits"},
        )
        response.raise_for_status()
        return response.json()


async def search_releases(query: str, limit: int = 10) -> dict:
    async with http.client("musicbrainz") as client:
        response = await client.get(
            f"{MUSICBRAINZ_BASE_URL}/release",
            params={"query": query, "limit": limit, "fmt": "json"},
        )
        response.raise_for_status()
        return response.json()


async def search_recordings(query: str, limit: int = 10) -> dict:
    async with http.client("musicbrainz") as client:
        response = await client.get(
            f"{MUSICBRAINZ_BASE_URL}/recording",
            params={"query": query, "limit": limit, "fmt": "json"},
        )
        response.raise_for_status()
        return response.json()
