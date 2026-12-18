"""HTTP seam: the settings API, here for the Cover art mode and ReplayGain settings."""

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.core.settings_router import router


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    app = FastAPI()
    app.include_router(router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    await engine.dispose()


async def test_cover_art_mode_defaults_to_embedded(client):
    settings = (await client.get("/api/settings")).json()

    assert settings["library.cover_art_mode"] == "embedded"


async def test_cover_art_mode_can_be_switched_to_file(client):
    response = await client.put("/api/settings/library.cover_art_mode", json={"value": "file"})

    assert response.status_code == 200
    assert (await client.get("/api/settings")).json()["library.cover_art_mode"] == "file"


async def test_cover_art_mode_refuses_anything_else(client):
    response = await client.put("/api/settings/library.cover_art_mode", json={"value": "folder"})

    assert response.status_code == 400
    assert response.json()["detail"] == "That isn't one of the choices for this setting."
    assert (await client.get("/api/settings")).json()["library.cover_art_mode"] == "embedded"


async def test_replaygain_defaults_to_on(client):
    settings = (await client.get("/api/settings")).json()

    assert settings["library.replaygain"] == "on"


async def test_replaygain_can_be_switched_off(client):
    response = await client.put("/api/settings/library.replaygain", json={"value": "off"})

    assert response.status_code == 200
    assert (await client.get("/api/settings")).json()["library.replaygain"] == "off"


async def test_replaygain_refuses_anything_else(client):
    response = await client.put("/api/settings/library.replaygain", json={"value": "true"})

    assert response.status_code == 400
    assert (await client.get("/api/settings")).json()["library.replaygain"] == "on"
