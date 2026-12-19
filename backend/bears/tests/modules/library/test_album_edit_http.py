"""Editing an album's fields over HTTP ("Edit album"): every track or none, one PID prompt,
Pending moves for every track that changes path, one Undo entry, and a hand Release link that
follows the album to its new name."""

import asyncio
from dataclasses import replace

from bears.core.library import LibraryAlbum, release_link, scan_library, set_hand_link
from bears.core.library_edits import moves
from bears.core.tags import read_tags, write_tags
from bears.tests.modules.library import test_track_edit_http as track_http

# The track modal's fixtures: a scanned Doolittle, the client, a fake Navidrome.
album = track_http.album
client = track_http.client
music = track_http.music
navidrome = track_http.navidrome
session_maker = track_http.session_maker

RENAMED_STAR = "The album's star and rating move to the new album “Doolittle (Remaster)”."


async def _album_id(client) -> int:
    (only,) = (await client.get("/api/library/albums")).json()["albums"]
    return only["id"]


async def test_the_form_shows_each_field_or_mixed(client, album, music):
    tracks = await album("Debaser", "Tame")
    tame = tracks["Tame"][1]
    write_tags(tame, replace(read_tags(tame), year=1990))
    await scan_library()

    response = await client.get(f"/api/library/albums/{await _album_id(client)}/tags")

    assert response.status_code == 200
    fields = response.json()["fields"]
    assert fields["album"] == {"value": "Doolittle", "mixed": False}
    assert fields["album_artist"] == {"value": "Pixies", "mixed": False}
    assert fields["year"] == {"value": None, "mixed": True}
    assert fields["album_artists"] == {"value": None, "mixed": False}


async def test_renaming_an_album_retags_every_track_prompts_once_and_waits_to_move(
    client, album, navidrome, music
):
    tracks = await album("Debaser", "Tame", "Wave of Mutilation")
    album_id = await _album_id(client)
    change = {"tags": {"album": "Doolittle (Remaster)"}}
    navidrome.scanning = True

    refused = await client.patch(f"/api/library/albums/{album_id}", json=change)
    shown = (
        await client.patch(f"/api/library/albums/{album_id}", json={**change, "dry_run": True})
    ).json()
    saved = await client.patch(
        f"/api/library/albums/{album_id}", json={**change, "confirm": shown["confirm"]}
    )
    await asyncio.sleep(0.05)
    edits = (await client.get("/api/library/edits")).json()

    assert refused.status_code == 409
    assert refused.headers["x-error-code"] == "confirmation_needed"
    assert shown["verdict"] == "changes"
    assert shown["messages"] == [RENAMED_STAR]
    assert shown["moving"] == 3
    assert shown["move_waits"] is True
    assert saved.status_code == 200
    assert [read_tags(p).album for _, p in tracks.values()] == ["Doolittle (Remaster)"] * 3
    assert len(edits) == 1
    assert edits[0]["label"] == "Edit album “Doolittle”"
    assert [f["outcome"] for f in edits[0]["files"]] == ["pending_move"] * 3

    navidrome.scanning = False
    await moves.settled()

    folder = music / "Pixies/Doolittle (Remaster)"
    assert sorted(p.name for p in folder.iterdir()) == [
        "01 - Debaser.mp3",
        "02 - Tame.mp3",
        "03 - Wave of Mutilation.mp3",
    ]
    assert saved.json()["album_id"] == await _album_id(client)


async def test_a_renamed_album_takes_its_lyrics_and_folder_cover_and_leaves_no_empty_folder(
    client, album, music
):
    await album("Debaser", "Tame")
    old = music / "Pixies/Doolittle"
    (old / "01 - Debaser.lrc").write_text("[00:01] lyrics")
    (old / "cover.jpg").write_bytes(b"jpeg")
    album_id = await _album_id(client)
    change = {"tags": {"album": "Doolittle (Remaster)"}}
    shown = (
        await client.patch(f"/api/library/albums/{album_id}", json={**change, "dry_run": True})
    ).json()

    saved = await client.patch(
        f"/api/library/albums/{album_id}", json={**change, "confirm": shown["confirm"]}
    )

    assert saved.status_code == 200
    assert sorted(p.name for p in (music / "Pixies/Doolittle (Remaster)").iterdir()) == [
        "01 - Debaser.lrc",
        "01 - Debaser.mp3",
        "02 - Tame.mp3",
        "cover.jpg",
    ]
    assert not old.exists()


async def test_a_failed_write_leaves_no_track_changed(client, album):
    tracks = await album("Debaser", "Tame", "Wave of Mutilation")
    album_id = await _album_id(client)
    tracks["Tame"][1].chmod(0o444)
    change = {"tags": {"album": "Doolittle (Remaster)", "year": 2014}}
    shown = (
        await client.patch(f"/api/library/albums/{album_id}", json={**change, "dry_run": True})
    ).json()

    failed = await client.patch(
        f"/api/library/albums/{album_id}", json={**change, "confirm": shown["confirm"]}
    )

    assert failed.status_code == 500
    assert failed.headers["x-error-code"] == "edit_failed"
    assert [read_tags(p).album for _, p in tracks.values()] == ["Doolittle"] * 3
    assert [read_tags(p).year for _, p in tracks.values()] == [1989] * 3
    assert (await client.get("/api/library/edits")).json() == []


async def test_a_hand_release_link_follows_the_renamed_album_and_its_undo(
    client, album, session_maker
):
    await album("Debaser", "Tame")
    album_id = await _album_id(client)
    async with session_maker() as s:
        key = (await s.get(LibraryAlbum, album_id)).key
        await set_hand_link(s, key, "deezer", "302127")
    change = {"tags": {"album": "Doolittle (Remaster)"}}
    shown = (
        await client.patch(f"/api/library/albums/{album_id}", json={**change, "dry_run": True})
    ).json()

    saved = (
        await client.patch(
            f"/api/library/albums/{album_id}", json={**change, "confirm": shown["confirm"]}
        )
    ).json()
    renamed = (await client.get(f"/api/library/albums/{saved['album_id']}")).json()
    undo = (
        await client.post(f"/api/library/edits/{saved['entry_id']}/undo", json={"dry_run": True})
    ).json()
    await client.post(
        f"/api/library/edits/{saved['entry_id']}/undo", json={"confirm": undo["confirm"]}
    )
    back = (await client.get(f"/api/library/albums/{await _album_id(client)}")).json()

    assert renamed["album"] == "Doolittle (Remaster)"
    assert renamed["release"] == {"source": "deezer", "release_id": "302127", "origin": "hand"}
    assert back["album"] == "Doolittle"
    assert back["release"] == {"source": "deezer", "release_id": "302127", "origin": "hand"}
    async with session_maker() as s:
        assert await release_link(s, key) is not None


async def test_editing_an_unknown_album_is_404(client, music):
    response = await client.patch("/api/library/albums/999", json={"tags": {"album": "x"}})

    assert response.status_code == 404
