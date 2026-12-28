"""Change cover on a Library album: the picked image (a link, or an upload) is written following
the Cover art mode as one undoable edit, and the album's cover follows. Real audio files in a
temp music folder; cover links are served from a dict."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.cover_search import CoverSearchResult, CoverSearchSource, set_cover_search_sources
from bears.core.covers import (
    CoverImage,
    find_front_cover,
    folder_cover_files,
    set_cover_fetcher,
    write_front_cover,
)
from bears.core.db import get_session
from bears.core.library import scan as scan_module
from bears.core.library_edits import engine as engine_module
from bears.core.library_edits import moves
from bears.core.models import Base
from bears.core.settings_store import set_setting
from bears.core.tags import TrackTags, write_tags
from bears.main import app
from bears.tests.core.picture_helpers import add_back_cover, back_covers

OLD = b"\x89PNG\r\n\x1a\n" + b"the old cover" * 10
NEW = b"\xff\xd8\xff\xe0" + b"the new cover" * 10
UPLOADED = b"\x89PNG\r\n\x1a\n" + b"an uploaded cover" * 10
BACK = b"\x89PNG\r\n\x1a\n" + b"a back cover" * 10
NEW_URL = "https://covers.test/new.jpg"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, scan_module, engine_module, moves):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await moves.stop()
    await engine.dispose()


@pytest.fixture
def music(tmp_path, monkeypatch):
    root = (tmp_path / "music").resolve()
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(scan_module.settings, "db_path", tmp_path / "state" / "bears.db")
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "")
    return root


@pytest.fixture
async def client(session_maker, music):
    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture(autouse=True)
def covers():
    """Cover links served from a dict, never the network."""
    served = {NEW_URL: NEW, "https://covers.test/page.html": b"<html>not an image</html>"}

    async def fetch(url: str) -> bytes:
        if url not in served:
            raise RuntimeError("404 Not Found")
        return served[url]

    set_cover_fetcher(fetch)
    yield served
    set_cover_fetcher(None)


@pytest.fixture
async def file_mode(session_maker):
    async with session_maker() as s:
        await set_setting(s, "library.cover_art_mode", "file")


@pytest.fixture
def album(music, audio_file, client):
    """Put Doolittle's tracks at the given paths (relative to the music folder) and scan; returns
    (album id, [track paths])."""

    async def _make(*relpaths: str):
        paths = []
        for number, relpath in enumerate(relpaths, start=1):
            path = audio_file("mp3", dest=music / relpath)
            write_tags(
                path,
                TrackTags(
                    title=f"Song {number}",
                    album="Doolittle",
                    album_artist="Pixies",
                    artist="Pixies",
                    track=number,
                ),  # fmt: skip
            )
            paths.append(path)
        await scan_module.scan_library()
        albums = (await client.get("/api/library/albums")).json()["albums"]
        assert len(albums) == 1, albums
        return albums[0]["id"], paths

    return _make


def _front(path) -> bytes | None:
    cover = find_front_cover(path)
    return cover.data if cover else None


async def _change_to_link(client, album_id: int, url: str = NEW_URL) -> httpx.Response:
    return await client.put(
        f"/api/library/albums/{album_id}/cover", json={"url": url, "source": "itunes"}
    )


async def _undo(client, entry_id: int) -> httpx.Response:
    return await client.post(f"/api/library/edits/{entry_id}/undo", json={})


async def _album_cover(client, album_id: int) -> bytes | None:
    response = await client.get(f"/api/library/albums/{album_id}/cover")
    return response.content if response.status_code == 200 else None


# --- Embedded mode ----------------------------------------------------------------------------


async def test_embedded_mode_embeds_the_link_in_every_track_and_undo_restores_each(client, album):
    album_id, (with_old, without) = await album(
        "Pixies/Doolittle/01.mp3", "Pixies/Doolittle/02.mp3"
    )
    write_front_cover(with_old, CoverImage.from_bytes(OLD))

    response = await _change_to_link(client, album_id)

    assert response.status_code == 200, response.text
    assert (_front(with_old), _front(without)) == (NEW, NEW)
    assert await _album_cover(client, album_id) == NEW

    undone = await _undo(client, response.json()["entry_id"])

    assert undone.status_code == 200, undone.text
    assert (_front(with_old), _front(without)) == (OLD, None)
    assert await _album_cover(client, album_id) == OLD


async def test_an_album_says_whether_it_has_a_folder_cover_navidrome_shows_first(
    client, album, music
):
    album_id, _ = await album("Pixies/Doolittle/01.mp3")
    before = (await client.get(f"/api/library/albums/{album_id}")).json()
    (music / "Pixies/Doolittle/folder.jpg").write_bytes(NEW)

    after = (await client.get(f"/api/library/albums/{album_id}")).json()

    assert (before["has_folder_cover"], after["has_folder_cover"]) == (False, True)


# --- File mode --------------------------------------------------------------------------------


def _folder_covers(folder) -> dict[str, bytes]:
    return {f.name: f.read_bytes() for f in folder_cover_files(folder)}


async def test_file_mode_replaces_the_folder_cover_and_clears_embedded_then_undo_restores(
    client, album, music, file_mode
):
    album_id, (first, second) = await album("Pixies/Doolittle/01.mp3", "Pixies/Doolittle/02.mp3")
    folder = music / "Pixies/Doolittle"
    (folder / "folder.png").write_bytes(OLD)
    write_front_cover(first, CoverImage.from_bytes(OLD))
    add_back_cover(first, BACK)

    response = await client.put(
        f"/api/library/albums/{album_id}/cover/upload",
        files={"file": ("whatever.bin", UPLOADED, "application/octet-stream")},
    )

    assert response.status_code == 200, response.text
    assert _folder_covers(folder) == {"cover.png": UPLOADED}
    assert (_front(first), _front(second)) == (None, None)
    assert await _album_cover(client, album_id) == UPLOADED

    undone = await _undo(client, response.json()["entry_id"])

    assert undone.status_code == 200, undone.text
    assert _folder_covers(folder) == {"folder.png": OLD}
    assert (_front(first), back_covers(first)) == (OLD, [BACK])
    assert await _album_cover(client, album_id) == OLD


async def test_file_mode_covers_each_folder_of_a_scattered_album_and_undo_leaves_none(
    client, album, music, file_mode
):
    album_id, _ = await album("Pixies/Doolittle/01.mp3", "Elsewhere/02.mp3")

    response = await _change_to_link(client, album_id)

    assert response.status_code == 200, response.text
    assert _folder_covers(music / "Pixies/Doolittle") == {"cover.jpg": NEW}
    assert _folder_covers(music / "Elsewhere") == {"cover.jpg": NEW}

    assert (await _undo(client, response.json()["entry_id"])).status_code == 200
    assert _folder_covers(music / "Pixies/Doolittle") == {}
    assert _folder_covers(music / "Elsewhere") == {}
    assert await _album_cover(client, album_id) is None


async def test_when_one_folder_cant_be_written_no_folder_or_file_changes(
    client, album, music, file_mode
):
    album_id, (first, second) = await album("A/01.mp3", "B/02.mp3")
    (music / "A/cover.png").write_bytes(OLD)
    add_back_cover(second, BACK)
    (music / "B").chmod(0o555)  # B's cover can't be written

    try:
        response = await _change_to_link(client, album_id)
    finally:
        (music / "B").chmod(0o755)

    assert response.status_code == 500
    assert "no file was changed" in response.json()["detail"]
    assert _folder_covers(music / "A") == {"cover.png": OLD}
    assert _folder_covers(music / "B") == {}
    assert back_covers(second) == [BACK]


# --- Bad picks, and the cover search ----------------------------------------------------------


async def test_a_link_that_isnt_an_image_changes_nothing(client, album):
    album_id, (track,) = await album("Pixies/Doolittle/01.mp3")
    write_front_cover(track, CoverImage.from_bytes(OLD))

    response = await _change_to_link(client, album_id, "https://covers.test/page.html")

    assert response.status_code == 422
    assert "JPEG or PNG" in response.json()["detail"]
    assert _front(track) == OLD


async def test_a_gone_album_is_a_404(client, album):
    await album("Pixies/Doolittle/01.mp3")

    assert (await _change_to_link(client, 9999)).status_code == 404


async def test_undo_twice_is_refused_with_the_reason(client, album):
    album_id, _ = await album("Pixies/Doolittle/01.mp3")
    entry_id = (await _change_to_link(client, album_id)).json()["entry_id"]
    await _undo(client, entry_id)

    again = await _undo(client, entry_id)

    assert again.status_code == 409
    assert "already been undone" in again.json()["detail"]


class _OneCover(CoverSearchSource):
    name = "one cover"

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        return [CoverSearchResult(source="itunes", url=NEW_URL, artist="Pixies", album=query)]


async def test_the_library_has_its_own_cover_search(client):
    set_cover_search_sources((_OneCover(),))
    try:
        response = await client.get("/api/library/cover-search", params={"q": "Doolittle"})
    finally:
        set_cover_search_sources(None)

    assert response.status_code == 200
    assert response.json() == {
        "results": [
            {
                "source": "itunes",
                "url": NEW_URL,
                "artist": "Pixies",
                "album": "Doolittle",
                "page_url": None,
            }
        ],
        "failed": [],
    }
