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


DEFAULT_TEMPLATE = "{album_artist}/{album}/{track:02d} - {title}.{ext}"
PICARD_TEMPLATE = (
    "{album_artist}/{album}[ ({album_comment})]/[Disc {disc_of_many}/]{track:02d} - {title}.{ext}"
)


async def _saved_template(client) -> str:
    return (await client.get("/api/settings")).json()["library.layout_template"]


async def test_a_layout_template_with_an_unknown_field_is_refused_and_names_it(client):
    response = await client.put(
        "/api/settings/library.layout_template", json={"value": "{albm}/{title}.{ext}"}
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Unknown field {albm} in the layout template. Usable fields: {album_artist}, {artist}, "
        "{album}, {album_comment}, {track}, {disc}, {disc_of_many}, {year}, {title}, {ext}."
    )
    assert await _saved_template(client) == DEFAULT_TEMPLATE


@pytest.mark.parametrize(
    ("template", "detail"),
    [
        (t, "The layout template has a formatting mistake. Check its braces and brackets.")
        for t in [
            *("{album}/{title.{ext}", "{0}", "{title!z}", "{}", "{track:q}", "{track[0]}"),
            *("{album}[ ({album_comment})/{title}.{ext}", "[Disc {disc_of_many}]]/{title}.{ext}"),
        ]
    ]
    + [
        (t, "The layout template must stay inside your music library folder.")
        for t in ["../x/{title}.{ext}", "/abs/{title}.{ext}"]
    ]
    + [
        (t, "The layout template must end in a file name, such as {title}.{ext}.")
        for t in ["", ".", "{album_artist}/{album}/", "{album}/.."]
    ],
)
async def test_an_unusable_layout_template_is_refused_in_plain_words(client, template, detail):
    response = await client.put("/api/settings/library.layout_template", json={"value": template})

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert await _saved_template(client) == DEFAULT_TEMPLATE


@pytest.mark.parametrize(
    "template", [DEFAULT_TEMPLATE, "{title}.{ext}", "{disc}-{year:04d}", PICARD_TEMPLATE]
)
async def test_a_usable_layout_template_is_saved(client, template):
    # Saved over something else first, so saving the default is a real change.
    await client.put("/api/settings/library.layout_template", json={"value": "{title}"})

    response = await client.put("/api/settings/library.layout_template", json={"value": template})

    assert response.status_code == 200
    assert await _saved_template(client) == template
