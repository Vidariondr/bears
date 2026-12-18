"""HTTP seam: what the importer's status tells the review page."""

import httpx

from bears.config import settings
from bears.main import app


async def test_status_gives_navidromes_artist_split_rules(monkeypatch):
    # Navidrome's defaults unless the user mirrored a custom Tags.Artists.Split.
    assert settings.navidrome_artist_split == [" / ", " feat. ", " feat ", " ft. ", " ft ", "; "]
    monkeypatch.setattr(settings, "navidrome_artist_split", [" & "])

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        body = (await client.get("/api/importer/status")).json()

    assert body["artist_split"] == [" & "]
