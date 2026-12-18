from bears.core import http

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"


def high_res_artwork_url(artwork_url: str | None) -> str | None:
    """iTunes only returns small artwork URLs, but the size is in the path: ask for 1200×1200."""
    if not artwork_url:
        return None
    return artwork_url.replace("/100x100bb.", "/1200x1200bb.")


async def search(term: str, entity: str = "song") -> dict:
    async with http.client("itunes") as client:
        response = await client.get(ITUNES_SEARCH_URL, params={"term": term, "entity": entity})
        response.raise_for_status()
        return response.json()
