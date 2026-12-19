"""Write Release to files over HTTP: a hand-linked MusicBrainz album gets its Release id on every
track and each matched track's release track id, as one album-wide edit with the PID prompt;
the link then comes from the tags, and Undo takes the ids out again."""

from sqlalchemy import select

from bears.core.library import (
    LibraryAlbum,
    LibraryTrack,
    ReleaseTrack,
    Tracklist,
    set_hand_link,
)
from bears.core.tags import read_tags
from bears.tests.modules.library import test_track_edit_http as track_http

# The track modal's fixtures: a scanned Doolittle, the client, a fake Navidrome.
album = track_http.album
client = track_http.client
music = track_http.music
navidrome = track_http.navidrome
session_maker = track_http.session_maker

MBID = "5b11f4ce-a62d-471e-81fc-a69a8278c7da"


async def _album_id(client) -> int:
    (only,) = (await client.get("/api/library/albums")).json()["albums"]
    return only["id"]


async def _link(session_maker, album_id: int, source: str = "musicbrainz") -> None:
    """Link the album by hand to a Release with Debaser and Tame (not the album's third track)."""
    async with session_maker() as s:
        key = (await s.get(LibraryAlbum, album_id)).key
        lengths = {t.title: t.length for t in await s.scalars(select(LibraryTrack))}
        tracks = [
            ReleaseTrack(1, n, title, "Pixies", lengths[title], f"rec-{n}", None, f"rt-{n}")
            for n, title in ((1, "Debaser"), (2, "Tame"))
        ]
        tracklist = Tracklist("Doolittle", "1989-04-17", "Official", "Album", tracks)
        release_id = MBID if source == "musicbrainz" else "302127"
        await set_hand_link(s, key, source, release_id, tracklist)


async def test_writing_the_release_puts_both_ids_in_the_files_and_undo_takes_them_out(
    client, album, session_maker
):
    tracks = await album("Debaser", "Tame", "Bonus")
    album_id = await _album_id(client)
    await _link(session_maker, album_id)
    url = f"/api/library/albums/{album_id}/write-release"

    shown = (await client.post(url, json={"dry_run": True})).json()
    written = await client.post(url, json={"confirm": shown["confirm"]})

    assert shown["verdict"] == "changes"
    assert shown["moving"] == 0
    assert shown["matched"] == 2
    assert shown["unmatched"] == 1
    assert written.status_code == 200, written.text
    paths = [p for _, p in tracks.values()]
    assert [read_tags(p).musicbrainz_albumid for p in paths] == [MBID] * 3
    assert [read_tags(p).musicbrainz_releasetrackid for p in paths] == ["rt-1", "rt-2", None]
    now = (await client.get(f"/api/library/albums/{written.json()['album_id']}")).json()
    assert now["release"] == {"source": "musicbrainz", "release_id": MBID, "origin": "tags"}
    assert now["missing_count"] == 0
    (entry,) = (await client.get("/api/library/edits")).json()
    assert entry["label"] == "Write Release to “Doolittle”"

    undo = (
        await client.post(f"/api/library/edits/{entry['id']}/undo", json={"dry_run": True})
    ).json()
    await client.post(f"/api/library/edits/{entry['id']}/undo", json={"confirm": undo["confirm"]})

    assert [read_tags(p).musicbrainz_albumid for p in paths] == [None] * 3
    assert [read_tags(p).musicbrainz_releasetrackid for p in paths] == [None] * 3
    back = (await client.get(f"/api/library/albums/{await _album_id(client)}")).json()
    assert back["release"] == {"source": "musicbrainz", "release_id": MBID, "origin": "hand"}


async def test_only_a_hand_linked_musicbrainz_album_can_be_written(client, album, session_maker):
    await album("Debaser", "Tame")
    album_id = await _album_id(client)
    url = f"/api/library/albums/{album_id}/write-release"

    unlinked = await client.post(url, json={"dry_run": True})
    await _link(session_maker, album_id, source="deezer")
    deezer = await client.post(url, json={"dry_run": True})

    assert unlinked.status_code == 409
    assert deezer.status_code == 409
    assert (await client.post("/api/library/albums/999/write-release", json={})).status_code == 404
