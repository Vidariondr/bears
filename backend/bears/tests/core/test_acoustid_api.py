"""HTTP seam: the AcoustID lookup request as it actually goes over the wire."""

from urllib.parse import parse_qs

import httpx

from bears.core.metadata_apis import acoustid


async def test_lookup_asks_for_recordings_and_releasegroups_in_acoustids_format(monkeypatch):
    monkeypatch.setattr(acoustid.settings, "acoustid_api_key", "testkey")
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"status": "ok", "results": []})

    reply = await acoustid.lookup_fingerprint(
        "AQAAfingerprint", 181, transport=httpx.MockTransport(handler)
    )

    assert reply == {"status": "ok", "results": []}
    (request,) = sent
    query = request.url.query.decode()
    # As AcoustID reads it: a "+" separates meta values; "%2B" would make one unknown value.
    assert "meta=recordings+releasegroups" in query
    assert parse_qs(query) == {
        "client": ["testkey"],
        "fingerprint": ["AQAAfingerprint"],
        "duration": ["181"],
        "meta": ["recordings releasegroups"],
        "format": ["json"],
    }
