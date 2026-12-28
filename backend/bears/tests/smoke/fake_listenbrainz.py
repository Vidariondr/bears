"""The smoke check's fake ListenBrainz: `api.listenbrainz.org` answered offline at the HTTP
transport (`fake_releases.py` hands it every request to that host), so Discovery's real client,
check and storage run. Test-only.

USERNAME (set by `__main__` before the checks) has PLAYLISTS: two Weekly Explorations, one with
four covers (a mosaic) and one with fewer (the bear mark), a Weekly Jams and a Daily Jams, plus
an LB Radio playlist Discovery must skip, and three older Daily Jams (DELETABLE) that only the
delete check uses. Their covers are Cover Art Archive images that
`server.py` serves itself (the browser may not leave the machine): it points
`coverartarchive.COVER_ART_ARCHIVE_BASE_URL` at COVERS_PATH and answers any image there.

The first Weekly Exploration's first track is the Library's LIBRARY_TRACK (same artist and
title), for the Playlist page's In Library mark.
"""

from dataclasses import dataclass

import httpx

from bears.tests.smoke import scenario

USERNAME = "smoke-listener"
# Where `server.py` serves the fake Cover Art Archive.
COVERS_PATH = "/smoke-caa"


@dataclass(frozen=True)
class FakeTrack:
    title: str
    artist: str
    album: str
    seconds: int
    recording_mbid: str
    # The fake cover's release; None: the track has no cover.
    cover: str | None


@dataclass(frozen=True)
class FakePlaylist:
    mbid: str
    series: str
    date: str
    title: str
    tracks: tuple[FakeTrack, ...]


def _mbid(n: int) -> str:
    return f"00000000-0000-4000-8000-{n:012d}"


def _track(n: int, title: str, artist: str, cover: bool = True) -> FakeTrack:
    return FakeTrack(
        title=title,
        artist=artist,
        album=f"{title} (Single)",
        seconds=180 + n,
        recording_mbid=_mbid(1000 + n),
        cover=_mbid(2000 + n) if cover else None,
    )


_LIBRARY = scenario.LIBRARY_TRACK.tags
EXPLORATION_TRACKS = (
    _track(1, _LIBRARY.title, _LIBRARY.artist),
    _track(2, "Northern Lights", "Aurora Fields"),
    _track(3, "Glass Harbour", "The Tidelines"),
    _track(4, "Slow Orbit", "Kepler Choir"),
    _track(5, "Paper Moons", "Aurora Fields"),
)
# In the second Weekly Exploration and in Weekly Jams: a Download request from one shows in both.
SHARED_TRACK = _track(7, "Driftwood", "Kelp")

PLAYLISTS = (
    FakePlaylist(
        _mbid(1),
        "weekly-exploration",
        "2026-12-20T23:13:00.000000+00:00",
        f"Weekly Exploration for {USERNAME}, week of 2026-12-21 Mon",
        EXPLORATION_TRACKS,
    ),
    FakePlaylist(
        _mbid(2),
        "weekly-exploration",
        "2026-12-13T23:13:00.000000+00:00",
        f"Weekly Exploration for {USERNAME}, week of 2026-12-14 Mon",
        (_track(6, "Static Bloom", "Low Orbit", cover=False), SHARED_TRACK),
    ),
    FakePlaylist(
        _mbid(3),
        "weekly-jams",
        "2026-12-20T23:07:00.000000+00:00",
        f"Weekly Jams for {USERNAME}, week of 2026-12-21 Mon",
        (_track(8, "Old Favourite", "The Regulars"), SHARED_TRACK),
    ),
    FakePlaylist(
        _mbid(4),
        "daily-jams",
        "2026-12-21T23:03:00.000000+00:00",
        f"Daily Jams for {USERNAME}, 2026-12-22 Tue",
        (_track(9, "Morning Coffee", "The Regulars"), _track(10, "Night Bus", "Kelp")),
    ),
    FakePlaylist(
        _mbid(5),
        "lb-radio",
        "2026-12-19T12:00:00.000000+00:00",
        "LB Radio for smoke tests",
        (_track(11, "Radio Song", "Somebody Else"),),
    ),
    # Older Daily Jams only the delete check uses (and deletes): no other check may rely on them.
    *(
        FakePlaylist(
            _mbid(n),
            "daily-jams",
            f"2026-12-{day}T23:03:00.000000+00:00",
            f"Daily Jams for {USERNAME}, 2026-12-{day + 1}",
            (_track(n + 6, f"Spare Song {n}", "The Spares", cover=False),),
        )
        for n, day in ((6, 18), (7, 17), (8, 16))
    ),
)
# The spare Daily Jams `checks_discovery.check_delete` deletes.
DELETABLE = PLAYLISTS[-3:]
SHOWN = tuple(p for p in PLAYLISTS if p.series != "lb-radio")


def _playlist(playlist: FakePlaylist, *, with_tracks: bool, username: str) -> dict:
    return {
        "identifier": f"https://listenbrainz.org/playlist/{playlist.mbid}",
        "title": playlist.title,
        "date": playlist.date,
        "creator": "troi-bot",
        "extension": {
            "https://musicbrainz.org/doc/jspf#playlist": {
                "additional_metadata": {"algorithm_metadata": {"source_patch": playlist.series}},
                "created_for": username,
                "public": True,
            }
        },
        "track": [_jspf_track(t) for t in playlist.tracks] if with_tracks else [],
    }


def _jspf_track(track: FakeTrack) -> dict:
    metadata: dict = {
        "artists": [
            {"artist_credit_name": track.artist, "artist_mbid": _mbid(9), "join_phrase": ""}
        ]
    }
    if track.cover:
        metadata |= {"caa_id": int(track.cover[-6:]), "caa_release_mbid": track.cover}
    return {
        "title": track.title,
        "creator": track.artist,
        "album": track.album,
        "duration": track.seconds * 1000,
        "identifier": [f"https://musicbrainz.org/recording/{track.recording_mbid}"],
        "extension": {"https://musicbrainz.org/doc/jspf#track": {"additional_metadata": metadata}},
    }


def reply(
    request: httpx.Request,
    playlists: tuple[FakePlaylist, ...] = PLAYLISTS,
    username: str = USERNAME,
) -> httpx.Response:
    """ListenBrainz's answer: `username`'s `playlists` (the README screenshots pass their own)."""
    path = request.url.path
    if path == f"/1/user/{username}/playlists/createdfor":
        listed = [
            {"playlist": _playlist(p, with_tracks=False, username=username)} for p in playlists
        ]
        return httpx.Response(
            200,
            json={"count": 100, "offset": 0, "playlist_count": len(listed), "playlists": listed},
        )
    for playlist in playlists:
        if path == f"/1/playlist/{playlist.mbid}":
            body = _playlist(playlist, with_tracks=True, username=username)
            return httpx.Response(200, json={"playlist": body})
    return httpx.Response(404, json={"code": 404, "error": "Not found"})


# --- Deezer's track search, for the Playlist page's Preview ------------------------------------

# Where `server.py` serves the fake Deezer previews (one generated tone for every track), and the
# server's own URL, which `server.py` sets before it starts: the browser may not leave the machine.
PREVIEWS_PATH = "/smoke-deezer-preview"
PUBLIC_URL = ""
# The one Playlist track Deezer has nothing for: ▶ toasts "No preview found for “<title>”".
NO_PREVIEW = EXPLORATION_TRACKS[2]


def deezer_search_track(request: httpx.Request) -> httpx.Response:
    """`api.deezer.com/search/track`: the Playlist track whose "artist title" is the query, with
    a preview on this server, or nothing."""
    query = request.url.params.get("q")
    found = [
        {
            "id": int(track.recording_mbid[-6:]),
            "title": track.title,
            "title_short": track.title,
            "title_version": "",
            "duration": track.seconds,
            "preview": f"{PUBLIC_URL}{PREVIEWS_PATH}/{track.recording_mbid}.mp3",
            "artist": {"name": track.artist},
            "album": {"title": track.album},
        }
        for playlist in PLAYLISTS
        for track in playlist.tracks
        if track != NO_PREVIEW and query == f"{track.artist} {track.title}"
    ][:1]
    return httpx.Response(200, json={"data": found, "total": len(found)})
