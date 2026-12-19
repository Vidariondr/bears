"""HTTP seam: which modules are enabled, so one module's page can leave out links to another
(e.g. the track modal's "Send to audio editor")."""

import httpx

from bears.config import settings
from bears.main import app


async def _modules() -> dict:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return (await client.get("/api/modules")).json()


async def test_every_module_is_enabled_by_default():
    assert await _modules() == {
        "discovery": True,
        "downloader": True,
        "importer": True,
        "library": True,
        "audio_editor": True,
    }


async def test_a_disabled_module_is_reported_off(monkeypatch):
    monkeypatch.setattr(settings, "module_audio_editor_enabled", False)

    assert (await _modules())["audio_editor"] is False
