"""Leftover folders over HTTP: the Library lists the folders in the music folder with no audio
under them (what's in each), deletes the ones the user picks as one Library edit that Undo puts
back, and Bears' own moves stop leaving one behind (a left-behind Folder cover goes along, or is
set aside with the edit)."""

from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core import jobs as jobs_module
from bears.core.db import get_session, make_engine
from bears.core.library import register_file, scan_library
from bears.core.library import scan as scan_module
from bears.core.library_edits import engine as engine_module
from bears.core.library_edits import moves
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app

NOTHING_LISTED = {"folders": [], "dismissed": []}


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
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
    """An mp3 at `relative` under the music folder, tagged as `album` by Pixies."""

    def _make(relative: str, album: str, title: str) -> Path:
        path = audio_file("mp3", dest=music / relative)
        write_tags(path, TrackTags(album=album, album_artist="Pixies", artist="Pixies",
                                   title=title, track=1))  # fmt: skip
        return path

    return _make


def _write(path: Path, data: bytes = b"jpeg") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _tree(folder: Path) -> list[str]:
    """Everything under `folder`, relative, with sub-folders ending in "/"."""
    return sorted(
        str(p.relative_to(folder)) + ("/" if p.is_dir() else "") for p in folder.rglob("*")
    )


# --- The list -----------------------------------------------------------------------------------


async def test_a_folder_with_only_a_cover_and_an_empty_disc_folder_is_listed(client, music, track):
    _write(music / "Bajm/Plomien Z Nieba/cover.jpg", b"12345")
    (music / "Bajm/Plomien Z Nieba/Disc 2").mkdir()
    track("Bajm/Płomień z nieba/01 - Song.mp3", "Płomień z nieba", "Song")
    await scan_library()

    response = await client.get("/api/library/leftover-folders")

    assert response.status_code == 200
    assert response.json() == {
        "folders": [
            {
                "path": "Bajm/Plomien Z Nieba",
                "files": [{"name": "cover.jpg", "size": 5}],
                "empty_folders": ["Disc 2"],
            }
        ],
        "dismissed": [],
    }


async def test_a_folder_with_an_audio_file_isnt_listed_nor_is_the_music_folder(
    client, music, track
):
    _write(music / "cover.jpg")
    track("Pixies/Doolittle/Disc 2/01 - Debaser.mp3", "Doolittle", "Debaser")
    _write(music / "Pixies/Doolittle/cover.jpg")
    await scan_library()

    response = await client.get("/api/library/leftover-folders")

    assert response.json() == NOTHING_LISTED


async def test_a_folder_holding_audio_navidrome_plays_but_bears_doesnt_read_isnt_listed(
    client, music
):
    # Navidrome 0.65.0's own list (its embedded mime_types.yaml) has .wma, .ape, .dsf, .wv...
    for name in ("Old/01.wma", "Rip/CD.ape", "Rip/CD.cue", "Hi-Res/01.dsf", "Pack/01.WV"):
        _write(music / name, b"not really audio")
    await scan_library()

    response = await client.get("/api/library/leftover-folders")

    assert response.json() == NOTHING_LISTED


# --- Delete and Undo ----------------------------------------------------------------------------


async def test_deleting_two_leftover_folders_is_one_edit_that_undo_puts_back(client, music, track):
    _write(music / "Bajm/Plomien Z Nieba/cover.jpg", b"one")
    (music / "Bajm/Plomien Z Nieba/Disc 2").mkdir()
    _write(music / "AC_DC/AC_DC/cover.jpg", b"two")
    _write(music / "AC_DC/AC_DC/cover.2.jpg", b"three")
    track("Bajm/Płomień z nieba/01 - Song.mp3", "Płomień z nieba", "Song")
    await scan_library()
    bajm_before = _tree(music / "Bajm/Plomien Z Nieba")
    acdc_before = _tree(music / "AC_DC")

    deleted = await client.post(
        "/api/library/leftover-folders/delete",
        json={"paths": ["Bajm/Plomien Z Nieba", "AC_DC/AC_DC"]},
    )

    assert deleted.status_code == 200
    assert not (music / "Bajm/Plomien Z Nieba").exists()
    assert not (music / "AC_DC").exists()  # left empty, so it went too
    assert (music / "Bajm/Płomień z nieba/01 - Song.mp3").exists()
    assert (await client.get("/api/library/leftover-folders")).json() == NOTHING_LISTED
    edits = (await client.get("/api/library/edits")).json()
    assert [e["label"] for e in edits] == ["Delete 2 Leftover folders"]
    assert edits[0]["id"] == deleted.json()["entry_id"]

    undone = await client.post(f"/api/library/edits/{edits[0]['id']}/undo", json={})

    assert undone.status_code == 200
    assert _tree(music / "Bajm/Plomien Z Nieba") == bajm_before
    assert _tree(music / "AC_DC") == acdc_before
    assert (music / "AC_DC/AC_DC/cover.2.jpg").read_bytes() == b"three"


async def test_a_folder_that_gained_audio_since_it_was_listed_is_refused(client, music, audio_file):
    _write(music / "Bajm/Plomien Z Nieba/cover.jpg")
    _write(music / "Alter_/Dancing with the Devil/cover.jpg")
    await scan_library()
    listed = (await client.get("/api/library/leftover-folders")).json()["folders"]
    audio_file("flac", dest=music / "Bajm/Plomien Z Nieba/Disc 2/01 - Song.flac")

    refused = await client.post(
        "/api/library/leftover-folders/delete", json={"paths": [f["path"] for f in listed]}
    )

    assert refused.status_code == 409
    assert [f["path"] for f in listed] == ["Alter_/Dancing with the Devil", "Bajm/Plomien Z Nieba"]
    assert refused.json()["detail"] == (
        "“Bajm/Plomien Z Nieba” has audio in it now, so nothing was deleted."
    )
    assert (music / "Bajm/Plomien Z Nieba/cover.jpg").exists()
    assert (music / "Alter_/Dancing with the Devil/cover.jpg").exists()
    assert (await client.get("/api/library/edits")).json() == []


# --- Bears' own moves leave no Leftover folder ---------------------------------------------------


async def _save(client, track_id: int, tags: dict) -> None:
    change = {"tags": tags}
    shown = await client.patch(f"/api/library/tracks/{track_id}", json={**change, "dry_run": True})
    saved = await client.patch(
        f"/api/library/tracks/{track_id}", json={**change, "confirm": shown.json()["confirm"]}
    )
    assert saved.status_code == 200, saved.text


async def _undo_last(client) -> None:
    entry = (await client.get("/api/library/edits")).json()[0]
    url = f"/api/library/edits/{entry['id']}/undo"
    shown = (await client.post(url, json={"dry_run": True})).json()
    undone = await client.post(url, json={"confirm": shown["confirm"]})
    assert undone.status_code == 200, undone.text


@pytest.mark.parametrize(
    ("into", "into_cover", "a_cover_ends_in"),
    [
        ("B", None, "Pixies/B/cover.jpg"),  # B has audio but no cover: it goes along
        ("C", b"C's own", None),  # C has its own: set aside with the edit
    ],
)
async def test_moving_a_folders_only_track_takes_its_cover_or_sets_it_aside(
    client, music, track, into, into_cover, a_cover_ends_in
):
    song = track("Pixies/A/01 - Song.mp3", "A", "Song")
    _write(music / "Pixies/A/cover.jpg", b"A's cover")
    track(f"Pixies/{into}/01 - Other.mp3", into, "Other")
    if into_cover:
        _write(music / f"Pixies/{into}/cover.jpg", into_cover)
    await scan_library()
    a_before = _tree(music / "Pixies/A")
    into_before = _tree(music / f"Pixies/{into}")

    await _save(client, await register_file(song), {"album": into})

    assert not (music / "Pixies/A").exists()  # pruned: nothing was left in it
    assert (music / f"Pixies/{into}/01 - Song.mp3").exists()
    if a_cover_ends_in:
        assert (music / a_cover_ends_in).read_bytes() == b"A's cover"
    else:
        assert (music / f"Pixies/{into}/cover.jpg").read_bytes() == into_cover
    assert (await client.get("/api/library/leftover-folders")).json() == NOTHING_LISTED

    await _undo_last(client)

    assert _tree(music / "Pixies/A") == a_before
    assert (music / "Pixies/A/cover.jpg").read_bytes() == b"A's cover"
    assert _tree(music / f"Pixies/{into}") == into_before


# --- Dismissed folders --------------------------------------------------------------------------
# A Dismissed folder is off the list, with everything under it, and never deleted, until the
# user brings it back. Dismissing changes no files, so it isn't a Library edit.

SYNC = "Phone Sync"  # a folder another tool keeps in the music folder, with no audio in it


async def _listed(client) -> tuple[list[str], list[str]]:
    shown = (await client.get("/api/library/leftover-folders")).json()
    return [f["path"] for f in shown["folders"]], [d["path"] for d in shown["dismissed"]]


async def _dismiss(client, *paths: str) -> None:
    response = await client.post("/api/library/leftover-folders/dismiss", json={"paths": paths})
    assert response.status_code == 204, response.text


async def test_a_dismissed_folder_stays_off_the_list_after_a_scan_and_isnt_a_library_edit(
    client, music
):
    _write(music / SYNC / ".stfolder/marker", b"")
    _write(music / SYNC / "notes.txt")
    _write(music / "Bajm/Plomien Z Nieba/cover.jpg")
    await scan_library()
    assert await _listed(client) == (["Bajm/Plomien Z Nieba", SYNC], [])

    await _dismiss(client, SYNC)
    await scan_library()

    assert await _listed(client) == (["Bajm/Plomien Z Nieba"], [SYNC])
    assert (music / SYNC / "notes.txt").exists()
    assert (await client.get("/api/library/edits")).json() == []


async def test_a_new_file_or_empty_sub_folder_in_a_dismissed_folder_doesnt_bring_it_back(
    client, music
):
    _write(music / SYNC / "notes.txt")
    await _dismiss(client, SYNC)

    _write(music / SYNC / "Camera/photo.jpg")
    (music / SYNC / "Empty").mkdir()

    assert await _listed(client) == ([], [SYNC])


async def test_two_ticked_folders_are_dismissed_at_once(client, music):
    _write(music / SYNC / "notes.txt")
    _write(music / "Bajm/Plomien Z Nieba/cover.jpg")
    _write(music / "AC_DC/AC_DC/cover.jpg")

    await _dismiss(client, SYNC, "Bajm/Plomien Z Nieba")

    assert await _listed(client) == (["AC_DC/AC_DC"], ["Bajm/Plomien Z Nieba", SYNC])


@pytest.mark.parametrize(
    ("asked", "detail"),
    [
        (SYNC, "“Phone Sync” is a Dismissed folder, so nothing was deleted."),
        (
            f"{SYNC}/Camera",
            "“Phone Sync/Camera” is in the Dismissed folder “Phone Sync”, so nothing was deleted.",
        ),  # fmt: skip
    ],
)
async def test_a_delete_naming_a_dismissed_folder_or_one_under_it_is_refused(
    client, music, asked, detail
):
    _write(music / SYNC / "notes.txt")
    _write(music / SYNC / "Camera/photo.jpg")
    _write(music / "Bajm/Plomien Z Nieba/cover.jpg")
    await _dismiss(client, SYNC)
    before = _tree(music)

    refused = await client.post(
        "/api/library/leftover-folders/delete", json={"paths": ["Bajm/Plomien Z Nieba", asked]}
    )

    assert refused.status_code == 409
    assert refused.json()["detail"] == detail
    assert _tree(music) == before
    assert (await client.get("/api/library/edits")).json() == []


async def test_a_folder_holding_a_dismissed_one_is_never_listed_whole_nor_deleted(client, music):
    # "Old" has no audio, but one of its folders is dismissed: its other folder is listed alone.
    _write(music / "Old/Sync/notes.txt")
    _write(music / "Old/Album/cover.jpg")
    await _dismiss(client, "Old/Sync")

    assert await _listed(client) == (["Old/Album"], ["Old/Sync"])
    refused = await client.post("/api/library/leftover-folders/delete", json={"paths": ["Old"]})
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "“Old” holds the Dismissed folder “Old/Sync”, so nothing was deleted."
    )
    assert (music / "Old/Sync/notes.txt").exists()


async def test_bring_back_lists_the_folder_again(client, music):
    _write(music / SYNC / "notes.txt")
    await _dismiss(client, SYNC)
    assert await _listed(client) == ([], [SYNC])

    brought = await client.post("/api/library/leftover-folders/bring-back", json={"path": SYNC})

    assert brought.status_code == 204
    assert await _listed(client) == ([SYNC], [])
    assert (await client.get("/api/library/edits")).json() == []


async def test_a_dismissed_folder_deleted_outside_bears_is_forgotten(client, music):
    _write(music / SYNC / "notes.txt")
    await _dismiss(client, SYNC)

    (music / SYNC / "notes.txt").unlink()
    (music / SYNC).rmdir()

    assert await _listed(client) == ([], [])
    (music / SYNC).mkdir()  # a new folder by that name later isn't dismissed
    assert await _listed(client) == ([SYNC], [])


async def test_a_dismissed_folder_that_gains_audio_and_loses_it_isnt_listed(
    client, music, audio_file
):
    _write(music / SYNC / "notes.txt")
    await _dismiss(client, SYNC)

    song = audio_file("flac", dest=music / SYNC / "01 - Song.flac")
    assert await _listed(client) == ([], [SYNC])
    song.unlink()

    assert await _listed(client) == ([], [SYNC])


async def test_only_a_leftover_folder_can_be_dismissed(client, music, audio_file):
    _write(music / SYNC / "notes.txt")
    audio_file("flac", dest=music / "Bajm/Plomien Z Nieba/01 - Song.flac")

    refused = await client.post(
        "/api/library/leftover-folders/dismiss", json={"paths": [SYNC, "Bajm/Plomien Z Nieba"]}
    )

    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "“Bajm/Plomien Z Nieba” has audio in it, so nothing was dismissed."
    )
    assert await _listed(client) == ([SYNC], [])


async def test_dismissing_an_already_dismissed_folder_again_changes_nothing(client, music):
    _write(music / SYNC / "notes.txt")
    await _dismiss(client, SYNC)

    await _dismiss(client, SYNC)  # from a list gone stale in another tab

    assert await _listed(client) == ([], [SYNC])


async def test_dismissing_a_folder_thats_gone_is_refused(client, music):
    refused = await client.post(
        "/api/library/leftover-folders/dismiss", json={"paths": ["Gone Away"]}
    )

    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "“Gone Away” is no longer in your music folder. Reload the list and try again."
    )
    assert await _listed(client) == ([], [])
