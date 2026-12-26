"""Helpers the Discovery HTTP tests share: a fake ListenBrainz, storing Playlists through a check,
reading the home and a Playlist page, and putting a track in the Library. The fixtures they rely
on (`session_maker`, `queue`, `client`, `downloader`) are in `conftest.py`."""

import json
from datetime import UTC, datetime

import httpx

from bears.core.library import LibraryAlbum, LibraryTrack
from bears.modules.discovery.listenbrainz_check import USERNAME_KEY

PLAYLIST_MBID = "8f2c0d7e-0000-4000-8000-000000000001"
COVER_RELEASE = "2763165d-02a2-414f-a26c-0362cc537baf"


def lb_track(title, artist, *, mbid=None, album="An Album", duration=200_000, caa_id=None):
    """One ListenBrainz playlist track, shaped like `fixtures/http/listenbrainz/playlist.json`.
    Its recording MBID is `mbid`, one made up from the title when None, or none at all when
    `mbid=""`."""
    metadata = {"artists": [{"artist_credit_name": artist, "join_phrase": ""}]}
    if caa_id is not None:
        metadata |= {"caa_id": caa_id, "caa_release_mbid": COVER_RELEASE}
    recording = "no-library-" + title if mbid is None else mbid
    return {
        "album": album,
        "creator": artist,
        "duration": duration,
        "title": title,
        "identifier": [f"https://musicbrainz.org/recording/{recording}"] if recording else [],
        "extension": {"https://musicbrainz.org/doc/jspf#track": {"additional_metadata": metadata}},
    }


def entry(
    playlist_mbid: str,
    series: str = "weekly-exploration",
    date: str = "2026-12-20T22:13:00.000000+00:00",
) -> dict:
    """One Playlist as ListenBrainz's createdfor list shows it."""
    return {
        "playlist": {
            "identifier": f"https://listenbrainz.org/playlist/{playlist_mbid}",
            "date": date,
            "title": f"{series} for rob",
            "track": [],
            "extension": {
                "https://musicbrainz.org/doc/jspf#playlist": {
                    "additional_metadata": {"algorithm_metadata": {"source_patch": series}}
                }
            },
        }
    }


def created_for(*entries: dict) -> dict:
    """ListenBrainz's createdfor body listing `entries`."""
    return {"count": len(entries), "offset": 0, "playlists": list(entries)}


def with_tracks(tracks: list[dict]) -> dict:
    """ListenBrainz's body for one Playlist made of `tracks`."""
    return {"playlist": {"track": tracks}}


def listenbrainz(listed: dict, playlist: dict):
    """A ListenBrainz answering its createdfor list with `listed` and any Playlist with
    `playlist`."""

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/playlists/createdfor"):
            return httpx.Response(200, json=listed)
        return httpx.Response(200, json=playlist)

    return reply


async def run_jobs(queue) -> None:
    while await queue._run_once():
        pass


async def check(client, queue) -> None:
    """Refresh and run the check (and anything else queued) to the end."""
    assert (await client.post("/api/discovery/refresh")).status_code == 202
    await run_jobs(queue)


async def listen_as(client, username: str = "rob") -> None:
    response = await client.put(f"/api/settings/{USERNAME_KEY}", json={"value": username})
    assert response.status_code == 200


async def store_playlist(client, queue, http_wire, tracks, playlist_mbid=PLAYLIST_MBID) -> int:
    """Let a check store one Weekly Exploration Playlist of `tracks`; returns its id (the only
    one stored)."""
    http_wire.respond(listenbrainz(created_for(entry(playlist_mbid)), with_tracks(tracks)))
    await listen_as(client)
    await check(client, queue)
    return (await card(client))["id"]


async def rows(client) -> dict:
    response = await client.get("/api/discovery/rows")
    assert response.status_code == 200
    return response.json()


async def card(client) -> dict:
    """The one Weekly Exploration card."""
    body = await rows(client)
    [playlist] = next(r for r in body["rows"] if r["series"] == "weekly-exploration")["playlists"]
    return playlist


async def page(client, playlist_id) -> dict:
    response = await client.get(f"/api/discovery/playlists/{playlist_id}")
    assert response.status_code == 200
    return response.json()


async def add_to_library(
    session_maker,
    title,
    artist,
    *,
    mbid=None,
    fmt="mp3",
    artists: list[str] | None = None,
    length: float | None = None,
) -> int:
    """A bare Library track row (its file doesn't exist), with `artists` as its Separate
    artists and `length` in seconds; returns its id."""
    async with session_maker() as session:
        track = LibraryTrack(
            path=f"/music/{artist}/{title}.{fmt}",
            size=1,
            mtime_ns=1,
            title=title,
            artist=artist,
            artists=None if artists is None else json.dumps(artists),
            musicbrainz_trackid=mbid,
            format=fmt,
            length=length,
            album_key=f"tags:{artist}",
            scanned_at=datetime.now(UTC),
        )
        session.add(track)
        await session.commit()
        return track.id


async def add_album_to_library(session_maker, album, album_artist) -> int:
    """A bare Library album row (no tracks); returns its id."""
    async with session_maker() as session:
        row = LibraryAlbum(
            key=f"tags:{album_artist}\n{album}",
            album=album,
            album_artist=album_artist,
            track_count=1,
        )
        session.add(row)
        await session.commit()
        return row.id
