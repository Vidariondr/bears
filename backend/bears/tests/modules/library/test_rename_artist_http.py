"""Rename artist over HTTP: every whole-name credit of an artist (track artist, album artist,
"X feat. Old", Separate artists) renamed Library-wide, onto an existing name as a merge, with
one preview, one prompt and one Undo."""

from pathlib import Path

import pytest

from bears.core.library import scan_library
from bears.core.library_edits import moves
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.tests.modules.library import test_track_edit_http as track_http

client = track_http.client
music = track_http.music
navidrome = track_http.navidrome
session_maker = track_http.session_maker

RENAME = "/api/library/artists/rename"


@pytest.fixture
def library(music, audio_file):
    """Files at the given paths (relative to the music folder) with the given tags, scanned."""

    async def _make(files: dict[str, TrackTags]) -> dict[str, Path]:
        paths = {}
        for rel, tags in files.items():
            path = audio_file("mp3", dest=music / rel)
            write_tags(path, tags)
            paths[rel] = path
        await scan_library()
        return paths

    return _make


def _tags(artist, album, title, album_artist=None, **extra) -> TrackTags:
    return TrackTags(
        artist=artist,
        album=album,
        album_artist=album_artist or artist,
        title=title,
        track=1,
        **extra,
    )


async def _rename(client, old: str, new: str) -> dict:
    """Preview, then rename with the preview's confirm; returns {preview, saved}."""
    body = {"name": old, "new_name": new}
    shown = (await client.post(RENAME, json={**body, "dry_run": True})).json()
    saved = await client.post(RENAME, json={**body, "confirm": shown["confirm"]})
    await moves.settled()
    return {"preview": shown, "saved": saved}


async def test_a_rename_changes_whole_names_only_and_keeps_separators(client, library, music):
    paths = await library(
        {
            "Rush/2112/01 - 2112.mp3": _tags("Rush", "2112", "2112"),
            "Rushmore/Rushmore/01 - Ode.mp3": _tags("Rushmore", "Rushmore", "Ode"),
            "Geddy Lee/My Favourite Headache/01 - Grace.mp3": _tags(
                "Geddy Lee feat. Rush", "My Favourite Headache", "Grace", album_artist="Geddy Lee"
            ),
        }
    )

    done = await _rename(client, "Rush", "Rush (band)")

    assert done["saved"].status_code == 200
    renamed = read_tags(music / "Rush (band)/2112/01 - 2112.mp3")
    assert (renamed.artist, renamed.album_artist) == ("Rush (band)", "Rush (band)")
    assert read_tags(paths["Rushmore/Rushmore/01 - Ode.mp3"]).artist == "Rushmore"
    guest = read_tags(paths["Geddy Lee/My Favourite Headache/01 - Grace.mp3"])
    assert (guest.artist, guest.album_artist) == ("Geddy Lee feat. Rush (band)", "Geddy Lee")


async def test_separate_artists_entries_are_renamed(client, library):
    paths = await library(
        {
            "Calvin Harris/Motion/01 - Outside.mp3": _tags(
                "Calvin Harris feat. Ellie Goulding",
                "Motion",
                "Outside",
                album_artist="Calvin Harris",
                artists=("Calvin Harris", "Ellie Goulding"),
            ),
        }
    )

    done = await _rename(client, "Ellie Goulding", "Ellie G.")

    assert done["saved"].status_code == 200
    tags = read_tags(paths["Calvin Harris/Motion/01 - Outside.mp3"])
    assert tags.artist == "Calvin Harris feat. Ellie G."
    assert tags.artists == ("Calvin Harris", "Ellie G.")
    (album,) = done["preview"]["albums"]
    assert album["album"] == "Motion"
    assert album["changes"] == [
        {"old": "Calvin Harris feat. Ellie Goulding", "new": "Calvin Harris feat. Ellie G."},
        {"old": "Calvin Harris; Ellie Goulding", "new": "Calvin Harris; Ellie G."},
    ]


async def test_the_preview_names_each_album_with_its_release_comment(client, library):
    await library(
        {
            "Pearl Jam/Black/01 - Black.mp3": _tags("Pearl Jam", "Black", "Black"),
            "Pearl Jam/Black (Streaming)/01 - Black.mp3": _tags(
                "Pearl Jam", "Black", "Black", album_comment="Streaming release"
            ),
        }
    )

    shown = await client.post(RENAME, json={"name": "Pearl Jam", "new_name": "PJ", "dry_run": True})

    named = {(a["album"], a["album_comment"]) for a in shown.json()["albums"]}
    assert named == {("Black", None), ("Black", "Streaming release")}


async def test_renaming_onto_an_existing_name_reports_the_merge_and_the_prompt(
    client, library, music
):
    await library(
        {
            "Daft punk/Homework/01 - Revolution 909.mp3": _tags(
                "Daft punk", "Homework", "Revolution 909"
            ),
            "Daft Punk/Discovery/01 - One More Time.mp3": _tags(
                "Daft Punk", "Discovery", "One More Time"
            ),
            "Daft Punk/Alive 1997/01 - Alive.mp3": _tags("Daft Punk", "Alive 1997", "Alive"),
            "Daft Punk/Alive 2007/01 - Alive.mp3": _tags("Daft Punk", "Alive 2007", "Alive"),
        }
    )

    done = await _rename(client, "Daft punk", "Daft Punk")

    shown = done["preview"]
    assert shown["merges_with"] == {"name": "Daft Punk", "albums": 3}
    assert shown["new_album_ids"] == 1
    assert shown["moving"] == 1
    assert shown["blocked"] == []
    assert shown["messages"] == [
        "“Daft punk” gets a new id in Navidrome (an artist's id comes from its name), so its "
        "star there is lost.",
        "1 album gets a new id; its star moves with it.",
        "1 track moves to a new folder.",
    ]
    assert done["saved"].status_code == 200
    assert read_tags(music / "Daft Punk/Homework/01 - Revolution 909.mp3").artist == "Daft Punk"
    albums = (await client.get("/api/library/albums", params={"artist": "Daft Punk"})).json()
    assert albums["artist"]["albums"] == 4


async def test_undo_restores_every_file(client, library, music):
    paths = await library(
        {
            "Rush/2112/01 - 2112.mp3": _tags("Rush", "2112", "2112"),
            "Rush/Moving Pictures/01 - Tom Sawyer.mp3": _tags(
                "Rush", "Moving Pictures", "Tom Sawyer"
            ),
            "Geddy Lee/My Favourite Headache/01 - Grace.mp3": _tags(
                "Geddy Lee feat. Rush", "My Favourite Headache", "Grace", album_artist="Geddy Lee"
            ),
        }
    )
    before = {rel: read_tags(p) for rel, p in paths.items()}
    entry = (await _rename(client, "Rush", "Rush (band)"))["saved"].json()["entry_id"]
    edits = (await client.get("/api/library/edits")).json()

    undo = (await client.post(f"/api/library/edits/{entry}/undo", json={"dry_run": True})).json()
    undone = await client.post(
        f"/api/library/edits/{entry}/undo", json={"confirm": undo["confirm"]}
    )
    await moves.settled()

    assert [e["label"] for e in edits] == ["Rename artist “Rush” to “Rush (band)”"]
    assert len(edits[0]["files"]) == 3
    assert undone.status_code == 200
    assert {rel: read_tags(p) for rel, p in paths.items()} == before
    assert not any((music / "Rush (band)").rglob("*.mp3"))


async def test_a_rename_waits_on_pending_moves_and_needs_a_credited_name(
    client, library, navidrome
):
    await library({"Rush/2112/01 - 2112.mp3": _tags("Rush", "2112", "2112")})
    navidrome.scanning = True
    body = {"name": "Rush", "new_name": "Rush (band)"}
    shown = (await client.post(RENAME, json={**body, "dry_run": True})).json()
    await client.post(RENAME, json={**body, "confirm": shown["confirm"]})

    again = await client.post(
        RENAME, json={"name": "Rush (band)", "new_name": "Rush", "dry_run": True}
    )
    nobody = await client.post(RENAME, json={"name": "Rushmore", "new_name": "X", "dry_run": True})

    assert shown["move_waits"] is True
    assert any("Waiting for Navidrome" in m for m in again.json()["blocked"])
    assert nobody.status_code == 404
    navidrome.scanning = False
    await moves.settled()
