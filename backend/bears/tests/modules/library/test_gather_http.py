"""Gather a Scattered album into one folder, through the HTTP API, on a temp music folder of real
audio files: the preview, the move with sidecars and Folder covers, clashes, what stays behind,
and Undo."""

from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import scan as scan_module
from bears.core.library_edits import engine as engine_module
from bears.core.library_edits import moves
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app

DOOLITTLE = {"album": "Doolittle", "album_artist": "Pixies", "artist": "Pixies"}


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


@pytest.fixture
def track(music, audio_file):
    """Put a tagged track at `relpath` in the music folder; returns its path."""

    def _make(relpath: str, **tags) -> Path:
        path = audio_file("mp3", dest=music / relpath)
        write_tags(path, TrackTags(**{**DOOLITTLE, **tags}))
        return path

    return _make


def _file(path: Path, content: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


async def _album_id(client, name: str = "Doolittle") -> int:
    response = await client.get("/api/library/albums", params={"q": name})
    assert response.status_code == 200, response.text
    return response.json()["albums"][0]["id"]


async def _gather_preview(client, album_id: int) -> dict:
    response = await client.get(f"/api/library/albums/{album_id}/gather")
    assert response.status_code == 200, response.text
    return response.json()


def _tree(root: Path) -> set[str]:
    return {str(p.relative_to(root)) for p in root.rglob("*")}


async def test_gather_moves_two_folders_with_their_sidecars_into_the_layout_folder(
    client, track, music
) -> None:
    track("old/a/Debaser.mp3", title="Debaser", track=1)
    _file(music / "old/a/Debaser.lrc")
    track("old/b/Tame.mp3", title="Tame", track=2)
    _file(music / "old/b/Tame.lrc")
    await scan_module.scan_library()
    album_id = await _album_id(client)

    preview = await _gather_preview(client, album_id)

    assert preview["into"] == "Pixies/Doolittle"
    assert preview["folder_count"] == 2
    assert [(t["from"], t["to"], t["clash"]) for t in preview["tracks"]] == [
        ("old/a/Debaser.mp3", "Pixies/Doolittle/01 - Debaser.mp3", False),
        ("old/b/Tame.mp3", "Pixies/Doolittle/02 - Tame.mp3", False),
    ]
    assert preview["blocked"] == []
    assert preview["left_behind"] == []

    response = await client.post(f"/api/library/albums/{album_id}/gather")

    assert response.status_code == 200, response.text
    assert response.json()["left_behind"] == []
    assert _tree(music) == {
        "Pixies",
        "Pixies/Doolittle",
        "Pixies/Doolittle/01 - Debaser.mp3",
        "Pixies/Doolittle/01 - Debaser.lrc",
        "Pixies/Doolittle/02 - Tame.mp3",
        "Pixies/Doolittle/02 - Tame.lrc",
    }
    album = (await client.get(f"/api/library/albums/{album_id}")).json()
    assert album["scattered"] is False
    assert {t["folder"] for t in album["tracks"]} == {"Pixies/Doolittle"}


async def test_a_clash_blocks_gather_and_is_listed(client, track, music) -> None:
    track("old/a/Debaser.mp3", title="Debaser", track=1)
    track("old/b/Tame.mp3", title="Tame", track=2)
    _file(music / "Pixies/Doolittle/02 - Tame.mp3", b"someone else's file")
    await scan_module.scan_library()
    album_id = await _album_id(client)

    preview = await _gather_preview(client, album_id)

    assert [(t["to"], t["clash"]) for t in preview["tracks"]] == [
        ("Pixies/Doolittle/01 - Debaser.mp3", False),
        ("Pixies/Doolittle/02 - Tame.mp3", True),
    ]
    assert preview["blocked"] == ["Another file is already where this track would go."]
    response = await client.post(f"/api/library/albums/{album_id}/gather")
    assert response.status_code == 409
    assert (music / "old/a/Debaser.mp3").exists()
    assert (music / "Pixies/Doolittle/02 - Tame.mp3").read_bytes() == b"someone else's file"


async def test_a_sidecar_whose_target_is_taken_clashes_too(client, track, music) -> None:
    track("old/a/Debaser.mp3", title="Debaser", track=1)
    _file(music / "old/a/Debaser.lrc")
    track("old/b/Tame.mp3", title="Tame", track=2)
    _file(music / "Pixies/Doolittle/01 - Debaser.lrc")
    await scan_module.scan_library()

    preview = await _gather_preview(client, await _album_id(client))

    assert preview["files"] == [
        {"from": "old/a/Debaser.lrc", "to": "Pixies/Doolittle/01 - Debaser.lrc", "clash": True}
    ]
    assert preview["blocked"] == ["Another file is already where this track would go."]


async def test_non_audio_files_stay_behind_and_are_listed_and_undo_restores_everything(
    client, track, music
) -> None:
    track("old/a/Debaser.mp3", title="Debaser", track=1)
    _file(music / "old/a/cover.jpg", b"\xff\xd8 cover")
    _file(music / "old/a/notes.txt")
    track("old/b/Tame.mp3", title="Tame", track=2)
    _file(music / "old/b/Tame.lrc")
    await scan_module.scan_library()
    album_id = await _album_id(client)
    before = _tree(music)

    preview = await _gather_preview(client, album_id)

    assert preview["files"] == [
        {"from": "old/b/Tame.lrc", "to": "Pixies/Doolittle/02 - Tame.lrc", "clash": False},
        {"from": "old/a/cover.jpg", "to": "Pixies/Doolittle/cover.jpg", "clash": False},
    ]
    assert preview["left_behind"] == [{"folder": "old/a", "files": ["notes.txt"]}]

    result = (await client.post(f"/api/library/albums/{album_id}/gather")).json()

    assert result["left_behind"] == [{"folder": "old/a", "files": ["notes.txt"]}]
    assert result["removed_folders"] == ["old/b"]
    assert (music / "Pixies/Doolittle/cover.jpg").read_bytes() == b"\xff\xd8 cover"
    assert (music / "old/a/notes.txt").exists()

    response = await client.post(f"/api/library/edits/{result['entry_id']}/undo")

    assert response.status_code == 200, response.text
    assert _tree(music) == before
    album = (await client.get(f"/api/library/albums/{album_id}")).json()
    assert album["scattered"] is True


async def test_a_second_folders_cover_is_set_aside_rather_than_left_behind(
    client, track, music
) -> None:
    track("old/a/Debaser.mp3", title="Debaser", track=1)
    _file(music / "old/a/cover.jpg", b"a's cover")
    track("old/b/Tame.mp3", title="Tame", track=2)
    _file(music / "old/b/cover.jpg", b"b's cover")
    (music / "old/b/Disc 2").mkdir()
    await scan_module.scan_library()
    album_id = await _album_id(client)
    before = _tree(music)

    preview = await _gather_preview(client, album_id)

    assert preview["files"] == [
        {"from": "old/a/cover.jpg", "to": "Pixies/Doolittle/cover.jpg", "clash": False},
    ]
    assert preview["left_behind"] == []

    result = (await client.post(f"/api/library/albums/{album_id}/gather")).json()

    assert result["left_behind"] == []
    assert not (music / "old").exists()
    assert (music / "Pixies/Doolittle/cover.jpg").read_bytes() == b"a's cover"

    response = await client.post(f"/api/library/edits/{result['entry_id']}/undo")

    assert response.status_code == 200, response.text
    assert _tree(music) == before
    assert (music / "old/b/cover.jpg").read_bytes() == b"b's cover"


async def test_a_two_disc_album_split_across_folders_ends_up_in_one_flat_folder(
    client, track, music
) -> None:
    # Not siblings: sibling folders holding one disc each would count as one album folder.
    track("rips/A/Debaser.mp3", title="Debaser", track=1, disc=1)
    track("downloads/B/Tame.mp3", title="Tame", track=1, disc=2)
    await scan_module.scan_library()
    album_id = await _album_id(client)
    assert (await client.get(f"/api/library/albums/{album_id}")).json()["scattered"] is True

    preview = await _gather_preview(client, album_id)
    response = await client.post(f"/api/library/albums/{album_id}/gather")

    assert preview["into"] == "Pixies/Doolittle"
    assert response.status_code == 200, response.text
    assert _tree(music) == {
        "Pixies",
        "Pixies/Doolittle",
        "Pixies/Doolittle/01 - Debaser.mp3",
        "Pixies/Doolittle/01 - Tame.mp3",
    }


async def test_gather_isnt_offered_on_an_album_in_one_folder(client, track) -> None:
    track("Pixies/Doolittle/01 - Debaser.mp3", title="Debaser", track=1)
    await scan_module.scan_library()
    album_id = await _album_id(client)

    response = await client.get(f"/api/library/albums/{album_id}/gather")

    assert response.status_code == 409
    assert response.json()["detail"] == "This album is already in one folder."


async def test_gather_waits_for_the_album_to_share_its_album_tags(client, track) -> None:
    track("old/a/Debaser.mp3", title="Debaser", track=1)
    track("old/b/Tame.mp3", title="Tame", track=2, album="DOOLITTLE")
    await scan_module.scan_library()
    album_id = await _album_id(client)

    preview = await _gather_preview(client, album_id)

    assert preview["blocked"] == [
        "Its tracks don't all have the same album and album artist tags. Edit the album first."
    ]
    assert (await client.post(f"/api/library/albums/{album_id}/gather")).status_code == 409
