"""A Playlist's own page: its tracks, each marked when the Library already has it, and the
"N in Library" count its card shows too."""

from bears.tests.modules.discovery.helpers import (
    COVER_RELEASE,
    add_to_library,
    card,
    lb_track,
    page,
    store_playlist,
)


async def test_a_playlist_page_shows_its_header_and_tracks_in_order(client, queue, http_wire):
    playlist_id = await store_playlist(
        client,
        queue,
        http_wire,
        [
            lb_track(
                "Emerald Rush", "Jon Hopkins", album="Singularity", duration=336_000, caa_id=7
            ),
            lb_track("Spoken", "Hidden Orchestra", album="Archipelago", duration=344_640),
        ],
    )

    body = await page(client, playlist_id)

    assert body["id"] == playlist_id
    assert body["series"] == "weekly-exploration"
    assert body["name"] == "Weekly Exploration"
    assert body["date"] == "2026-12-20T22:13:00+00:00"
    assert body["track_count"] == 2
    assert body["in_library"] == 0
    first, second = body["tracks"]
    assert (first["title"], first["artist"], first["album"], first["duration"]) == (
        "Emerald Rush",
        "Jon Hopkins",
        "Singularity",
        336,
    )
    assert first["cover"] == f"https://coverartarchive.org/release/{COVER_RELEASE}/7-250.jpg"
    assert first["library_track_id"] is None
    assert (second["title"], second["duration"], second["cover"]) == ("Spoken", 345, None)


async def test_an_in_library_track_says_its_library_files_format(
    client, queue, http_wire, session_maker
):
    # The player can't play every format (no browser decodes AIFF): the page says which it is.
    await add_to_library(session_maker, "Song", "Artist", fmt="aiff")
    playlist_id = await store_playlist(
        client, queue, http_wire, [lb_track("Song", "Artist"), lb_track("Other", "Artist")]
    )

    tracks = (await page(client, playlist_id))["tracks"]

    assert [t["library_format"] for t in tracks] == ["aiff", None]


async def test_a_playlist_that_does_not_exist_is_not_found(client):
    response = await client.get("/api/discovery/playlists/404")

    assert response.status_code == 404
    assert response.json()["detail"]


async def test_opening_a_playlist_clears_its_new_mark(client, queue, http_wire):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    assert (await card(client))["new"] is True

    response = await client.post(f"/api/discovery/playlists/{playlist_id}/opened")

    assert response.status_code == 204
    assert (await card(client))["new"] is False
    assert (await page(client, playlist_id))["new"] is False


async def test_in_library_matches_by_recording_mbid_then_by_artist_and_title(
    client, queue, http_wire, session_maker
):
    by_mbid = await add_to_library(
        session_maker, "Emerald Rush (Original Mix)", "Jon Hopkins", mbid="4b8ac19a"
    )
    by_name = await add_to_library(session_maker, "Song", "Artist")
    playlist_id = await store_playlist(
        client,
        queue,
        http_wire,
        [
            # Spelled differently, but the same recording.
            lb_track("Emerald Rush", "Jon Hopkins", mbid="4b8ac19a"),
            # No Library file has this recording MBID: artist + title decide, normalised
            # (case, width, spacing).
            lb_track("  ＳＯＮＧ ", "artist", mbid="other-recording"),
            # Near-misses that must not match.
            lb_track("Song (Live)", "Artist"),
            lb_track("Song (Remix)", "Artist"),
            lb_track("Song", "Another Artist"),
        ],
    )

    body = await page(client, playlist_id)

    assert [t["library_track_id"] for t in body["tracks"]] == [by_mbid, by_name, None, None, None]
    assert body["in_library"] == 2
    assert (await card(client))["in_library"] == 2


async def test_a_library_track_of_another_recording_is_in_library_only_at_the_same_length(
    client, queue, http_wire, session_maker
):
    library_id = await add_to_library(
        session_maker, "Song", "Artist", mbid="studio-take", length=200.0
    )
    playlist_id = await store_playlist(
        client,
        queue,
        http_wire,
        [
            # Both have a recording MBID and they differ: another recording of the same song,
            # which counts only when its length is within 3 s of the file's.
            lb_track("Song", "Artist", mbid="live-take", duration=260_000),
            lb_track("Song", "Artist", mbid="other-edition", duration=None),
            lb_track("Song", "Artist", mbid="explicit-take", duration=202_000),
            # No recording MBID on the Playlist side: artist + title decide.
            lb_track("Song", "Artist", mbid=""),
        ],
    )

    body = await page(client, playlist_id)

    assert [t["library_track_id"] for t in body["tracks"]] == [None, None, library_id, library_id]


async def test_another_editions_recording_of_a_library_song_counts_in_library(
    client, queue, http_wire, session_maker
):
    # The user's "Without You" (discovery-backlog 01): the file has the clean take, ListenBrainz
    # lists the explicit one, on another edition of the album.
    await add_to_library(
        session_maker,
        "Without You",
        "Avicii; Sandro Cavazza",
        mbid="5e4fa98a-1303-4ed6-b751-4952ba24f190",
        fmt="flac",
        length=182.0,
    )
    track = lb_track(
        "Without You",
        "Avicii feat. Sandro Cavazza",
        mbid="079ee901-df42-4b44-b32d-7973bad674c3",
        duration=181_673,
    )
    await store_playlist(client, queue, http_wire, [track, lb_track("Other", "Artist")])

    assert (await card(client))["in_library"] == 1


async def test_in_library_is_worked_out_on_each_read(client, queue, http_wire, session_maker):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    assert (await card(client))["in_library"] == 0

    # Accepted into the Library after the Playlist was stored.
    library_id = await add_to_library(session_maker, "Spoken", "Hidden")

    assert (await card(client))["in_library"] == 1
    assert [t["library_track_id"] for t in (await page(client, playlist_id))["tracks"]] == [
        library_id
    ]
