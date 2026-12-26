"""HTTP seam: changing what Accept album writes. **Edit tags** keeps the chosen Release and lays
the user's edits over its tags (its MusicBrainz ids stay); an edited Artist drops the Release's
Separate artists unless the user fills them. **Tag by hand** drops Releases for a hand-filled
form and writes no MusicBrainz ids.

Scenario and fixtures: `test_album_accept_http` (Pixies' *Doolittle* dropped as a folder)."""

from bears.core.tags import TrackTags, read_tags, write_tags
from bears.modules.importer.models import PendingImport
from bears.tests.modules.importer import test_album_accept_http as scene
from bears.tests.modules.importer.test_album_accept_http import (
    DOOLITTLE,
    _album,
    _drain,
    _services,
)

# The scenario's fixtures, used here by name.
_fresh_caches = scene._fresh_caches
client = scene.client
length = scene.length
maker = scene.maker
queue = scene.queue
rescans = scene.rescans


async def _accepted_tags(client, maker, queue, member_id: str):
    started = await client.post("/api/importer/albums/a1/accept", json={})
    assert started.status_code == 200, started.text
    await _drain(queue)
    async with maker() as s:
        row = await s.get(PendingImport, member_id)
    assert row.status == "accepted"
    return read_tags(row.library_path)


async def _edit(client, edits: dict) -> dict:
    answer = await client.put("/api/importer/albums/a1/tag-edits", json=edits)
    assert answer.status_code == 200, answer.text
    return answer.json()


# --- Edit tags --------------------------------------------------------------------------------


async def test_an_edited_title_and_artist_reach_the_file_with_the_releases_ids_kept(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))

    await _edit(
        client,
        {"album": {}, "tracks": {"1-2": {"title": "Tame (Demo)", "artist": "Black Francis"}}},
    )
    tags = await _accepted_tags(client, maker, queue, "p2")

    assert (tags.title, tags.artist, tags.album, tags.track) == (
        "Tame (Demo)",
        "Black Francis",
        "Doolittle",
        2,
    )
    assert tags.musicbrainz_albumid == DOOLITTLE
    assert tags.musicbrainz_releasetrackid == f"{DOOLITTLE}-rt-2"
    assert tags.musicbrainz_trackid == "rec-2"


async def test_an_edited_artist_drops_the_releases_separate_artists_unless_they_are_filled(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))

    await _edit(
        client,
        {
            "album": {"album_artist": "Pixies & Friends", "genre": ["Indie Rock"]},
            "tracks": {
                "1-1": {"artist": "Pixies & Kim Deal"},
                "1-2": {"artist": "Pixies & Kim Deal", "artists": ["Pixies", "Kim Deal"]},
            },
        },
    )
    await _accepted_tags(client, maker, queue, "p1")

    async with maker() as s:
        rows = {n: await s.get(PendingImport, f"p{n}") for n in (1, 2, 3)}
    first, second, third = (read_tags(rows[n].library_path) for n in (1, 2, 3))
    # Edited without Separate artists: no list, so Navidrome's split applies.
    assert (first.artist, first.artists) == ("Pixies & Kim Deal", None)
    assert (second.artist, second.artists) == ("Pixies & Kim Deal", ("Pixies", "Kim Deal"))
    # Not edited: the Release's own.
    assert (third.artist, third.artists) == ("Pixies", ("Pixies",))
    assert (third.album_artist, third.album_artists) == ("Pixies & Friends", None)
    assert third.genre == ("Indie Rock",)


async def test_a_members_will_be_shows_the_edits_and_undo_drops_them(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))

    album = await _edit(
        client, {"album": {"album": "Doolittle (Demos)"}, "tracks": {"1-2": {"title": "Tame?"}}}
    )
    will_be = {m["id"]: m["will_be"] for m in album["members"]}
    assert (will_be["p2"]["title"], will_be["p2"]["album"]) == ("Tame?", "Doolittle (Demos)")
    assert album["tag_edits"]["tracks"]["1-2"]["title"] == "Tame?"
    # The tracklist stays the Release's: the panel lays the edits over it.
    assert album["tracks"][1]["title"] == "Tame"

    album = await _edit(client, {"album": {}, "tracks": {}})
    assert album["members"][1]["will_be"]["title"] == "Tame"
    assert album["tag_edits"]["tracks"] == {}


async def test_the_album_is_named_as_edit_tags_and_tag_by_hand_will_write_it(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))

    album = await _edit(
        client,
        {"album": {"album": "Doolittle (Demos)", "album_artist": "Pixies & Friends"}, "tracks": {}},
    )
    assert (album["album"], album["album_artist"], album["album_artists"]) == (
        "Doolittle (Demos)",
        "Pixies & Friends",
        [],
    )
    # The Release's own names stay on its Candidate, for the form's "typed back" check.
    chosen = next(c for c in album["candidates"] if c["id"] == album["chosen_id"])
    assert (chosen["album"], chosen["album_artist"]) == ("Doolittle", "Pixies")

    hand = (await client.post("/api/importer/albums/a1/tag-by-hand")).json()["tag_by_hand"]
    hand["album"]["album"] = "Live Bootleg"
    hand["album"]["album_artist"] = "Someone"
    album = (await client.put("/api/importer/albums/a1/tag-by-hand", json=hand)).json()
    assert (album["album"], album["album_artist"], album["album_artists"]) == (
        "Live Bootleg",
        "Someone",
        [],
    )


async def test_choosing_another_release_drops_the_edits(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    album = await _edit(client, {"album": {"album": "Mine"}, "tracks": {}})

    chosen = next(c for c in album["candidates"] if c["id"] == album["chosen_id"])
    album = (await client.put("/api/importer/albums/a1/release", json=chosen)).json()
    assert album["tag_edits"]["album"]["album"] is None


# --- Tag by hand ------------------------------------------------------------------------------


async def _by_hand(client) -> dict:
    answer = await client.post("/api/importer/albums/a1/tag-by-hand")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _save_hand(client, hand: dict) -> dict:
    answer = await client.put("/api/importer/albums/a1/tag-by-hand", json=hand)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_tag_by_hand_is_prefilled_from_the_files_and_numbered_in_their_order(
    client, maker, audio_file, http_wire, length
) -> None:
    folder = await _album(client, maker, audio_file, [1, 2, 3])
    # One file says its track number; the others go by file name around it.
    write_tags(folder / "02 - Tame.mp3", TrackTags(title="Tame (bootleg)", track=1))
    http_wire.respond(_services(length))

    album = await _by_hand(client)

    assert album["chosen_id"] is None and album["tracks"] is None
    hand = album["tag_by_hand"]
    assert (hand["album"]["album"], hand["album"]["album_artist"]) == ("old album", "Pixies")
    rows = {r["member_id"]: r for r in hand["rows"]}
    assert [rows[m]["track"] for m in ("p2", "p1", "p3")] == [1, 2, 3]
    assert rows["p2"]["title"] == "Tame (bootleg)"  # the file's own title first
    assert rows["p1"]["artist"] == "Pixies"  # else its best Candidate's
    assert album["blockers"] == []


async def test_tag_by_hand_takes_the_disc_from_a_disc_subfolder(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(
        client,
        maker,
        audio_file,
        [1],
        extra={"CD2/01 - Bonus.mp3": [], "CD2/02 - Encore.mp3": []},
    )
    http_wire.respond(_services(length))

    rows = {r["member_id"]: r for r in (await _by_hand(client))["tag_by_hand"]["rows"]}

    assert (rows["p1"]["disc"], rows["p1"]["track"]) == (None, 1)
    bonus, encore = (r for m, r in rows.items() if m != "p1")
    assert [(bonus["disc"], bonus["track"]), (encore["disc"], encore["track"])] == [(2, 1), (2, 2)]


async def test_accept_album_waits_for_every_title_and_a_track_number_of_its_own(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2, 3])
    http_wire.respond(_services(length))
    hand = (await _by_hand(client))["tag_by_hand"]

    hand["rows"][0]["title"] = ""
    hand["rows"][2]["track"] = hand["rows"][1]["track"]
    album = await _save_hand(client, hand)

    assert album["blockers"] == ["1 file without a title", "2 files on one track number"]
    assert (await client.post("/api/importer/albums/a1/accept", json={})).status_code == 409


async def test_tag_by_hand_writes_the_form_and_no_musicbrainz_ids(
    client, maker, audio_file, http_wire, length, queue
) -> None:
    folder = await _album(client, maker, audio_file, [1, 2])
    write_tags(
        folder / "01 - Debaser.mp3",
        TrackTags(
            musicbrainz_albumid=DOOLITTLE,
            musicbrainz_releasetrackid="rt",
            musicbrainz_trackid="rec",
        ),
    )
    http_wire.respond(_services(length))
    hand = (await _by_hand(client))["tag_by_hand"]
    hand["album"] = {"album": "Live in Boston", "album_artist": "Pixies", "year": 1988, "genre": []}
    first = next(r for r in hand["rows"] if r["member_id"] == "p1")
    first.update(title="Debaser (live)", artist="Pixies & Kim Deal", artists=["Pixies", "Kim Deal"])
    await _save_hand(client, hand)

    tags = await _accepted_tags(client, maker, queue, "p1")

    assert (tags.title, tags.album, tags.year, tags.track) == (
        "Debaser (live)",
        "Live in Boston",
        1988,
        1,
    )
    assert tags.artists == ("Pixies", "Kim Deal")
    assert (
        tags.musicbrainz_albumid,
        tags.musicbrainz_releasetrackid,
        tags.musicbrainz_trackid,
    ) == (
        None,
        None,
        None,
    )


async def test_choosing_a_release_leaves_tag_by_hand(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, [1, 2])
    http_wire.respond(_services(length))
    release = (await client.get("/api/importer/albums/a1")).json()["candidates"][0]
    await _by_hand(client)

    album = (await client.put("/api/importer/albums/a1/release", json=release)).json()

    assert album["tag_by_hand"] is None and album["tracks"] is not None
