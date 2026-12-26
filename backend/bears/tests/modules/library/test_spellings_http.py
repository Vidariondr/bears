"""Spelled two ways over HTTP: the Library lists artists credited under two spellings (as
Navidrome splits the tags), Use this spelling keeps one through Rename artist with one Undo,
and Not the same artist hides a group until another spelling joins it."""

from bears.core.library import scan_library
from bears.core.library_edits import moves
from bears.core.tags import TrackTags, read_tags
from bears.tests.modules.library import test_rename_artist_http as rename_http
from bears.tests.modules.library import test_track_edit_http as track_http

client = track_http.client
music = track_http.music
navidrome = track_http.navidrome
session_maker = track_http.session_maker
library = rename_http.library
_tags = rename_http._tags

SPELLINGS = "/api/library/spellings"
RENAME = rename_http.RENAME


def _shown(groups: list[dict]) -> list[list[tuple[str, int]]]:
    return [[(s["name"], s["tracks"]) for s in g["spellings"]] for g in groups]


async def _groups(client) -> list[list[tuple[str, int]]]:
    return _shown((await client.get(SPELLINGS)).json()["groups"])


async def _keep(client, spellings: list[str], keep: str) -> dict:
    """Use this spelling: Rename artist's preview of the others onto `keep`, then the rename."""
    others = [s for s in spellings if s != keep]
    body = {"name": others[0], "also": others[1:], "new_name": keep}
    shown = (await client.post(RENAME, json={**body, "dry_run": True})).json()
    saved = await client.post(RENAME, json={**body, "confirm": shown["confirm"]})
    await moves.settled()
    return {"preview": shown, "saved": saved}


async def _undo(client, entry: int) -> None:
    undo = (await client.post(f"/api/library/edits/{entry}/undo", json={"dry_run": True})).json()
    done = await client.post(f"/api/library/edits/{entry}/undo", json={"confirm": undo["confirm"]})
    assert done.status_code == 200
    await moves.settled()


async def test_one_artist_spelled_two_ways_is_one_group_with_the_ascii_spelling_first(
    client, library
):
    await library(
        {
            "All‐4‐One/A/01 - I Swear.mp3": _tags("All‐4‐One", "A", "I Swear"),
            "All-4-One/B/01 - One.mp3": _tags("All-4-One", "B", "One"),
            "All-4-One/B/02 - Two.mp3": _tags("All-4-One", "B", "Two"),
            "AronChupa/C/01 - Llama.mp3": _tags(
                "AronChupa & Little Sis Nora",
                "C",
                "Llama",
                album_artist="AronChupa & Little Sis Nora",
            ),
        }
    )

    assert await _groups(client) == [[("All-4-One", 2), ("All‐4‐One", 1)]]


async def test_a_tie_puts_the_ascii_spelling_first(client, library):
    await library(
        {
            "All‐4‐One/A/01 - I Swear.mp3": _tags("All‐4‐One", "A", "I Swear"),
            "All-4-One/B/01 - One.mp3": _tags("All-4-One", "B", "One"),
        }
    )

    assert await _groups(client) == [[("All-4-One", 1), ("All‐4‐One", 1)]]


async def test_split_parts_are_compared_not_whole_credits(client, library):
    await library(
        {
            "AronChupa/A/01 - Llama.mp3": _tags("AronChupa", "A", "Llama"),
            "Little Sis Nora/B/01 - Hey.mp3": _tags(
                "Aronchupa Ft. Little Sis Nora", "B", "Hey", album_artist="Little Sis Nora"
            ),
        }
    )

    assert await _groups(client) == [[("AronChupa", 1), ("Aronchupa", 1)]]


async def test_use_this_spelling_renames_the_other_and_undo_brings_it_back(client, library, music):
    paths = await library(
        {
            "All‐4‐One/A/01 - I Swear.mp3": _tags("All‐4‐One", "A", "I Swear"),
            "All-4-One/B/01 - One.mp3": _tags("All-4-One", "B", "One"),
        }
    )

    done = await _keep(client, ["All-4-One", "All‐4‐One"], "All-4-One")

    assert done["preview"]["albums"][0]["changes"] == [{"old": "All‐4‐One", "new": "All-4-One"}]
    assert done["preview"]["merges_with"] == {"name": "All-4-One", "albums": 1}
    assert done["saved"].status_code == 200
    assert read_tags(music / "All-4-One/A/01 - I Swear.mp3").artist == "All-4-One"
    assert await _groups(client) == []

    await _undo(client, done["saved"].json()["entry_id"])

    assert read_tags(paths["All‐4‐One/A/01 - I Swear.mp3"]).artist == "All‐4‐One"
    assert await _groups(client) == [[("All-4-One", 1), ("All‐4‐One", 1)]]


async def test_three_spellings_merge_in_one_edit_with_one_undo(client, library, music):
    paths = await library(
        {
            "AronChupa/A/01 - Llama.mp3": _tags("AronChupa", "A", "Llama"),
            "AronChupa/A/02 - Hey.mp3": _tags("AronChupa", "A", "Hey"),
            "Aronchupa/B/01 - Rave.mp3": _tags("Aronchupa", "B", "Rave"),
            "ARONCHUPA/C/01 - Loud.mp3": _tags("ARONCHUPA", "C", "Loud"),
        }
    )
    assert await _groups(client) == [[("AronChupa", 2), ("ARONCHUPA", 1), ("Aronchupa", 1)]]

    done = await _keep(client, ["AronChupa", "ARONCHUPA", "Aronchupa"], "AronChupa")
    edits = (await client.get("/api/library/edits")).json()

    assert done["saved"].status_code == 200
    assert [e["label"] for e in edits] == ["Rename artist “ARONCHUPA”, “Aronchupa” to “AronChupa”"]
    assert "“ARONCHUPA”, “Aronchupa” get new ids in Navidrome" in done["preview"]["messages"][0]
    assert await _groups(client) == []
    assert {read_tags(p).artist for p in (music / "AronChupa").rglob("*.mp3")} == {"AronChupa"}

    await _undo(client, done["saved"].json()["entry_id"])

    assert read_tags(paths["Aronchupa/B/01 - Rave.mp3"]).artist == "Aronchupa"
    assert read_tags(paths["ARONCHUPA/C/01 - Loud.mp3"]).artist == "ARONCHUPA"
    assert len(await _groups(client)) == 1


async def test_not_the_same_artist_hides_a_group_until_a_new_spelling_joins(
    client, library, audio_file, music
):
    await library(
        {
            "Alter/A/01 - One.mp3": _tags("Alter", "A", "One"),
            "Alter_/B/01 - Two.mp3": _tags("Alter_", "B", "Two"),
        }
    )
    group = {"spellings": ["Alter", "Alter_"]}

    hidden = await client.post(f"{SPELLINGS}/dismiss", json=group)
    await scan_library()
    after_rescan = (await client.get(SPELLINGS)).json()

    assert hidden.status_code == 204
    assert after_rescan["groups"] == []
    assert _shown(after_rescan["hidden"]) == [[("Alter", 1), ("Alter_", 1)]]

    flagged = await client.post(f"{SPELLINGS}/flag", json=group)

    assert flagged.status_code == 204
    assert await _groups(client) == [[("Alter", 1), ("Alter_", 1)]]

    await client.post(f"{SPELLINGS}/dismiss", json=group)
    third = audio_file("mp3", dest=music / "ALTER/C/01 - Three.mp3")
    rename_http.write_tags(third, TrackTags(artist="ALTER", album="C", title="Three", track=1))
    await scan_library()
    shown = (await client.get(SPELLINGS)).json()

    assert _shown(shown["groups"]) == [[("ALTER", 1), ("Alter", 1), ("Alter_", 1)]]
    assert shown["hidden"] == []
