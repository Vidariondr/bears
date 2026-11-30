import httpx

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"


async def search(term: str, entity: str = "song") -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(ITUNES_SEARCH_URL, params={"term": term, "entity": entity})
        response.raise_for_status()
        return response.json()
