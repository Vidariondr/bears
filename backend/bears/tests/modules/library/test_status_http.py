"""HTTP seam: the Library module answers under its own prefix."""

import httpx

from bears.main import app


async def test_library_status_answers_under_its_prefix():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/library/status")

    assert response.json() == {"module": "library", "status": "ok"}
