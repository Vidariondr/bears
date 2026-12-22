"""A Playlist's own page: its tracks, each marked when the Library already has it, and the
"N in Library" count its card shows too."""

from datetime import UTC, datetime

import httpx

from bears.core.library import LibraryTrack

USERNAME_KEY = "discovery.listenbrainz_username"
PLAYLIST_MBID = "8f2c0d7e-0000-4000-8000-000000000001"
COVER_RELEASE = "2763165d-02a2-414f-a26c-0362cc537baf"


def lb_track(title, artist, *, mbid=None, album="An Album", duration=200_000, caa_id=None):
    """One ListenBrainz playlist track, shaped like `fixtures/http/listenbrainz/playlist.json`."""
    metadata = {"artists": [{"artist_credit_name": artist, "join_phrase": ""}]}
    if caa_id is not None:
        metadata |= {"caa_id": caa_id, "caa_release_mbid": COVER_RELEASE}
    return {
        "album": album,
        "creator": artist,
        "duration": duration,
        "title": title,
        "identifier": [f"https://musicbrainz.org/recording/{mbid or 'no-library-' + title}"],
        "extension": {"https://musicbrainz.org/doc/jspf#track": {"additional_metadata": metadata}},
    }


def listenbrainz(tracks, playlist_mbid=PLAYLIST_MBID):
    """A ListenBrainz with one Weekly Exploration Playlist made of `tracks`."""
    entry = {
        "playlist": {
            "identifier": f"https://listenbrainz.org/playlist/{playlist_mbid}",
            "date": "2026-12-20T22:13:00.000000+00:00",
            "title": "Weekly Exploration for rob, week of 2026-12-21 Mon",
            "track": [],
            "extension": {
                "https://musicbrainz.org/doc/jspf#playlist": {
                    "additional_metadata": {
                        "algorithm_metadata": {"source_patch": "weekly-exploration"}
                    }
                }
            },
        }
    }

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/playlists/createdfor"):
            return httpx.Response(200, json={"count": 1, "offset": 0, "playlists": [entry]})
        return httpx.Response(200, json={"playlist": {"track": tracks}})

    return reply


async def store_playlist(client, queue, http_wire, tracks, playlist_mbid=PLAYLIST_MBID) -> int:
    """Let a check store one Playlist of `tracks`; returns its id (the only one stored)."""
    http_wire.respond(listenbrainz(tracks, playlist_mbid))
    await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": "rob"})
    assert (await client.post("/api/discovery/refresh")).status_code == 202
    while await queue._run_once():
        pass
    return (await card(client))["id"]


async def card(client) -> dict:
    body = (await client.get("/api/discovery/rows")).json()
    [playlist] = next(r for r in body["rows"] if r["series"] == "weekly-exploration")["playlists"]
    return playlist


async def page(client, playlist_id) -> dict:
    response = await client.get(f"/api/discovery/playlists/{playlist_id}")
    assert response.status_code == 200
    return response.json()


async def add_to_library(session_maker, title, artist, *, mbid=None) -> int:
    async with session_maker() as session:
        track = LibraryTrack(
            path=f"/music/{artist}/{title}.mp3",
            size=1,
            mtime_ns=1,
            title=title,
            artist=artist,
            musicbrainz_trackid=mbid,
            format="mp3",
            album_key=f"tags:{artist}",
            scanned_at=datetime.now(UTC),
        )
        session.add(track)
        await session.commit()
        return track.id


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


async def test_in_library_is_worked_out_on_each_read(client, queue, http_wire, session_maker):
    playlist_id = await store_playlist(client, queue, http_wire, [lb_track("Spoken", "Hidden")])
    assert (await card(client))["in_library"] == 0

    # Accepted into the Library after the Playlist was stored.
    library_id = await add_to_library(session_maker, "Spoken", "Hidden")

    assert (await card(client))["in_library"] == 1
    assert [t["library_track_id"] for t in (await page(client, playlist_id))["tracks"]] == [
        library_id
    ]
