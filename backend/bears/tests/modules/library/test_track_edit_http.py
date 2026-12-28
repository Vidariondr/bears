"""Editing one Library track over HTTP (the track modal): reading its tags, the live preview,
saving with or without the PID confirmation, Pending moves, and the Recent edits with Undo."""

import asyncio
from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import register_file, scan_library
from bears.core.library import scan as scan_module
from bears.core.library_edits import engine as engine_module
from bears.core.library_edits import moves
from bears.core.models import Base
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.main import app
from bears.tests.core.test_library_edits import FakeNavidrome

DOOLITTLE = TrackTags(album="Doolittle", album_artist="Pixies", artist="Pixies", year=1989)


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
def music(tmp_path, monkeypatch, session_maker):
    root = (tmp_path / "music").resolve()
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(scan_module.settings, "db_path", tmp_path / "state" / "bears.db")
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "")
    monkeypatch.setattr(moves, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(moves, "RETRY_SECONDS", 0.01)
    return root


@pytest.fixture
def navidrome(music, http_wire, monkeypatch):
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "admin")
    monkeypatch.setattr(scan_module.settings, "navidrome_url", "http://navidrome:4533")
    monkeypatch.setattr(scan_module.settings, "navidrome_password", "secret")
    fake = FakeNavidrome()
    http_wire.respond(fake)
    return fake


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
def album(music, audio_file):
    """Doolittle's first songs at their layout paths, scanned; returns {title: (id, path)}."""

    async def _make(*titles: str, **extra) -> dict[str, tuple[int, Path]]:
        tracks = {}
        for number, title in enumerate(titles, start=1):
            path = audio_file("mp3", dest=music / f"Pixies/Doolittle/{number:02d} - {title}.mp3")
            write_tags(path, TrackTags(**{**DOOLITTLE.as_dict(), **extra}, title=title,
                                       track=number))  # fmt: skip
            tracks[title] = path
        await scan_library()
        return {t: (await register_file(p), p) for t, p in tracks.items()}

    return _make


async def test_get_track_shows_every_tag_and_the_file(client, album):
    ((track_id, _),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()

    response = await client.get(f"/api/library/tracks/{track_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["tags"]["title"] == "Debaser"
    assert body["tags"]["album_artist"] == "Pixies"
    assert body["tags"]["year"] == 1989
    assert body["tags"]["musicbrainz_releasetrackid"] == "rt-1"
    assert body["path"] == "Pixies/Doolittle/01 - Debaser.mp3"
    assert body["format"] == "mp3"
    assert body["pending_move"] is None


async def test_a_title_edit_saves_with_no_confirmation(client, album, music):
    ((track_id, old),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()

    shown = await client.patch(
        f"/api/library/tracks/{track_id}",
        json={"tags": {"title": "Debaser (Live)"}, "dry_run": True},
    )
    saved = await client.patch(
        f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser (Live)"}}
    )

    assert shown.json()["verdict"] == "unchanged"
    assert shown.json()["moves_to"] == "Pixies/Doolittle/01 - Debaser (Live).mp3"
    assert saved.status_code == 200
    assert saved.json()["tags"]["title"] == "Debaser (Live)"
    new = music / "Pixies/Doolittle/01 - Debaser (Live).mp3"
    assert read_tags(new).title == "Debaser (Live)"
    assert not old.exists()
    edits = (await client.get("/api/library/edits")).json()
    assert [e["label"] for e in edits] == ["Edit “Debaser”"]


async def _picard_named_track(music, audio_file) -> int:
    """A track Picard laid out with Windows-compatible names: `:` in the album became `_`."""
    path = audio_file(
        "mp3", dest=music / "Backstreet Boys/The Hits_ Chapter One/01 - I Want It That Way.mp3"
    )
    artist = "Backstreet Boys"
    tags = TrackTags(album="The Hits: Chapter One", album_artist=artist, artist=artist,
                     title="I Want It That Way", track=1)  # fmt: skip
    write_tags(path, tags)
    await scan_library()
    return await register_file(path)


async def test_a_title_edit_keeps_a_picard_named_track_in_its_folder(client, music, audio_file):
    track_id = await _picard_named_track(music, audio_file)

    shown = await client.patch(
        f"/api/library/tracks/{track_id}",
        json={"tags": {"title": "I Want It That Way (radio edit)"}, "dry_run": True},
    )

    assert shown.json()["moves_to"] == (
        "Backstreet Boys/The Hits_ Chapter One/01 - I Want It That Way (radio edit).mp3"
    )


async def test_without_windows_compatible_names_the_edit_keeps_the_colon(client, music, audio_file):
    track_id = await _picard_named_track(music, audio_file)
    turned_off = await client.put(
        "/api/settings/library.windows_compatible_names", json={"value": "off"}
    )

    shown = await client.patch(
        f"/api/library/tracks/{track_id}",
        json={"tags": {"title": "I Want It That Way (radio edit)"}, "dry_run": True},
    )

    assert turned_off.status_code == 200
    assert shown.json()["moves_to"] == (
        "Backstreet Boys/The Hits: Chapter One/01 - I Want It That Way (radio edit).mp3"
    )


async def test_an_album_edit_needs_confirmation_and_says_why(client, album):
    tracks = await album("Debaser", "Tame")
    track_id, path = tracks["Tame"]
    change = {"tags": {"album": "Tame (Single)"}}

    refused = await client.patch(f"/api/library/tracks/{track_id}", json=change)
    shown = (
        await client.patch(f"/api/library/tracks/{track_id}", json={**change, "dry_run": True})
    ).json()
    saved = await client.patch(
        f"/api/library/tracks/{track_id}", json={**change, "confirm": shown["confirm"]}
    )

    assert refused.status_code == 409
    assert refused.headers["x-error-code"] == "confirmation_needed"
    assert "This track leaves “Doolittle” and becomes its own album." in refused.json()["detail"]
    assert shown["verdict"] == "changes"
    assert "This track leaves “Doolittle” and becomes its own album." in shown["messages"]
    assert saved.status_code == 200
    assert saved.json()["tags"]["album"] == "Tame (Single)"


async def test_clearing_a_field_removes_it(client, album):
    ((track_id, path),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()

    shown = (
        await client.patch(
            f"/api/library/tracks/{track_id}", json={"tags": {"year": None}, "dry_run": True}
        )
    ).json()
    await client.patch(
        f"/api/library/tracks/{track_id}",
        json={"tags": {"year": None}, "confirm": shown["confirm"]},
    )

    assert read_tags(path).year is None


async def test_a_path_change_becomes_a_pending_move(client, album, navidrome, music):
    tracks = await album("Debaser", "Tame", musicbrainz_releasetrackid="rt-1")
    track_id, old = tracks["Debaser"]
    navidrome.scanning = True

    saved = await client.patch(
        f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser (Live)"}}
    )
    await asyncio.sleep(0.05)
    track = (await client.get(f"/api/library/tracks/{track_id}")).json()
    albums = (await client.get("/api/library/albums")).json()
    pending_only = (await client.get("/api/library/albums?filter=pending_move")).json()
    detail = (await client.get(f"/api/library/albums/{albums['albums'][0]['id']}")).json()
    again = await client.patch(
        f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser (Demo)"}}
    )
    edits = (await client.get("/api/library/edits")).json()

    assert saved.status_code == 200
    assert saved.json()["pending_move"] == "Pixies/Doolittle/01 - Debaser (Live).mp3"
    assert track["pending_move"] == "Pixies/Doolittle/01 - Debaser (Live).mp3"
    assert read_tags(old).title == "Debaser (Live)"
    assert albums["counts"]["pending_move"] == 1
    assert albums["albums"][0]["pending_move"] is True
    assert pending_only["total"] == 1
    assert [t["pending_move"] for t in detail["tracks"]] == [True, False]
    assert again.status_code == 409
    assert "Waiting for Navidrome" in again.json()["detail"]
    assert edits[0]["files"][0]["outcome"] == "pending_move"

    navidrome.scanning = False
    await moves.settled()

    assert (await client.get(f"/api/library/tracks/{track_id}")).json()["pending_move"] is None
    assert read_tags(music / "Pixies/Doolittle/01 - Debaser (Live).mp3").title == "Debaser (Live)"


async def test_undo_puts_the_track_back(client, album):
    ((track_id, old),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()
    await client.patch(f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser!"}})
    entry = (await client.get("/api/library/edits")).json()[0]

    undone = await client.post(f"/api/library/edits/{entry['id']}/undo", json={})
    edits = (await client.get("/api/library/edits")).json()

    assert undone.status_code == 200
    assert read_tags(old).title == "Debaser"
    assert edits[0]["label"] == "Edit “Debaser”"
    assert edits[0]["undone"] is True


async def test_an_edit_and_its_undo_list_as_one_undone_entry(client, album):
    ((track_id, _),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()
    await client.patch(f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser!"}})
    await client.patch(f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser?"}})
    first, second = reversed((await client.get("/api/library/edits")).json())

    undone = await client.post(f"/api/library/edits/{second['id']}/undo", json={})
    edits = (await client.get("/api/library/edits")).json()

    assert [(e["id"], e["undone"]) for e in edits] == [(second["id"], True), (first["id"], False)]
    assert edits[0]["created_at"] == second["created_at"]
    undo = edits[0]["undo"]
    assert undo["id"] == undone.json()["entry_id"]
    assert undo["created_at"] >= second["created_at"]
    assert [f["outcome"] for f in undo["files"]] == ["done"]
    assert edits[1]["undo"] is None


async def test_an_undo_whose_move_back_waits_shows_on_the_undone_entry(client, album, navidrome):
    ((track_id, _),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()
    await client.patch(f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser!"}})
    await moves.settled()
    (entry,) = (await client.get("/api/library/edits")).json()
    navidrome.scanning = True

    await client.post(f"/api/library/edits/{entry['id']}/undo", json={})
    await asyncio.sleep(0.05)
    (shown,) = (await client.get("/api/library/edits")).json()

    assert shown["id"] == entry["id"]
    assert shown["undone"] is True
    assert [f["outcome"] for f in shown["files"]] == ["done"]
    assert [f["outcome"] for f in shown["undo"]["files"]] == ["pending_move"]
    assert shown["undo"]["files"][0]["move_to"] == "Pixies/Doolittle/01 - Debaser.mp3"

    navidrome.scanning = False
    await moves.settled()
    (settled,) = (await client.get("/api/library/edits")).json()
    assert [f["outcome"] for f in settled["undo"]["files"]] == ["done"]


@pytest.mark.parametrize("dry_run", [False, True])
async def test_an_undo_cant_itself_be_undone(client, album, dry_run):
    ((track_id, old),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()
    await client.patch(f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser!"}})
    entry = (await client.get("/api/library/edits")).json()[0]
    undone = await client.post(f"/api/library/edits/{entry['id']}/undo", json={})
    before = (await client.get("/api/library/edits")).json()

    refused = await client.post(
        f"/api/library/edits/{undone.json()['entry_id']}/undo", json={"dry_run": dry_run}
    )

    assert refused.status_code == 409
    assert refused.headers["X-Error-Code"] == "edit_refused"
    assert refused.json()["detail"] == "An Undo can't itself be undone."
    assert read_tags(old).title == "Debaser"
    assert (await client.get("/api/library/edits")).json() == before


async def test_undo_is_refused_when_the_file_changed_outside_bears(client, album, music):
    ((track_id, _),) = (await album("Debaser", musicbrainz_releasetrackid="rt-1")).values()
    await client.patch(f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser!"}})
    entry = (await client.get("/api/library/edits")).json()[0]
    write_tags(music / "Pixies/Doolittle/01 - Debaser!.mp3", TrackTags(title="Someone else"))

    refused = await client.post(f"/api/library/edits/{entry['id']}/undo", json={})

    assert refused.status_code == 409
    assert "changed outside Bears" in refused.json()["detail"]


async def test_editing_an_unknown_track_is_404(client, music):
    response = await client.patch("/api/library/tracks/999", json={"tags": {"title": "x"}})

    assert response.status_code == 404


async def test_the_track_s_genres_show_and_can_be_edited(client, album):
    ((track_id, path),) = (
        await album("Debaser", musicbrainz_releasetrackid="rt-1", genre=("Rock", "Indie"))
    ).values()

    shown = (await client.get(f"/api/library/tracks/{track_id}")).json()
    saved = await client.patch(
        f"/api/library/tracks/{track_id}", json={"tags": {"genre": ["Alternative"]}}
    )

    assert shown["tags"]["genre"] == ["Rock", "Indie"]
    assert saved.status_code == 200
    assert read_tags(path).genre == ("Alternative",)


async def test_another_edit_keeps_every_genre_of_the_file(client, album):
    ((track_id, _),) = (
        await album("Debaser", musicbrainz_releasetrackid="rt-1", genre=("Rock", "Indie"))
    ).values()

    saved = await client.patch(
        f"/api/library/tracks/{track_id}", json={"tags": {"title": "Debaser (Live)"}}
    )

    assert saved.json()["tags"]["genre"] == ["Rock", "Indie"]
