from bears.core import http

DEEZER_BASE_URL = "https://api.deezer.com"


async def get_playlist(playlist_id: str) -> dict:
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/playlist/{playlist_id}")
        response.raise_for_status()
        return response.json()


async def search_album(query: str) -> dict:
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/search/album", params={"q": query})
        response.raise_for_status()
        return response.json()


async def search_track(query: str) -> dict:
    async with http.client("deezer") as client:
        response = await client.get(f"{DEEZER_BASE_URL}/search/track", params={"q": query})
        response.raise_for_status()
        return response.json()
