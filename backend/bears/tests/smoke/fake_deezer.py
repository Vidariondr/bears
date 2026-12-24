"""The smoke server's fake Deezer for Discovery's Search: what `fake_releases._reply` answers for a
Search query (`SEARCH_TERM`, `PICK_TERM`, `FAILING_TERM`) and for `/track/{id}`. Every other
Deezer request keeps its answer (the Library's Find Release, the Playlist page's preview search),
so Search's answers branch on the query alone. Covers and previews point at the smoke server (the
browser may not leave the machine)."""

import re

import httpx

from bears.tests.smoke import fake_listenbrainz, scenario

# What the Search smoke check types: Deezer answers `SEARCH_TRACKS` for it.
SEARCH_TERM = "oscillators"
# A query Deezer answers with an error: the "Couldn't reach Deezer" state.
FAILING_TERM = "deezer is down"
# A query with no hits at all.
NOTHING_TERM = "zzzxq"

# Picking tracks to download: Deezer answers `PICK_TRACKS` for it.
PICK_TERM = "sawtooth"

_LIBRARY = scenario.LIBRARY_TRACK.tags
assert _LIBRARY is not None

# (Deezer id, title, artist): the first is the Library's track (In Library); ten in all, so the
# Tracks group has a "Show more".
SEARCH_TRACKS = [
    (7001, _LIBRARY.title, _LIBRARY.artist),
    *[(7001 + n, f"Square Wave {n}", "The Oscillators") for n in range(1, 10)],
]

_EXPLORED = fake_listenbrainz.EXPLORATION_TRACKS[1]
_SHARED = fake_listenbrainz.SHARED_TRACK
# (Deezer id, title, artist, album): the same song twice (album and best-of), a track of the
# first Weekly Exploration (a request from Search shows on its Playlist row), and the track
# `check_picks` requested from a Playlist (it shows Requested here).
SAWTOOTH = "Sawtooth"
PICK_TRACKS = [
    (7101, SAWTOOTH, "The Oscillators", "Waveforms"),
    (7102, SAWTOOTH, "The Oscillators", "Best of the Oscillators"),
    (7103, _EXPLORED.title, _EXPLORED.artist, "Waveforms"),
    (7104, _SHARED.title, _SHARED.artist, "Waveforms"),
]


def _track(deezer_id: int, title: str, artist: str, album: str = "Waveforms") -> dict:
    album_id = deezer_id + 100
    server = fake_listenbrainz.PUBLIC_URL
    return {
        "id": deezer_id,
        "title": title,
        "title_short": title,
        "title_version": "",
        "duration": 200 + deezer_id % 100,
        "preview": f"{server}{fake_listenbrainz.PREVIEWS_PATH}/{deezer_id}.mp3",
        "artist": {"id": 6001, "name": artist},
        "album": {
            "id": album_id,
            "title": album,
            "cover_medium": (
                f"{server}{fake_listenbrainz.COVERS_PATH}/release/deezer-{album_id}/front-250.jpg"
            ),
        },
    }


def search_track(request: httpx.Request) -> httpx.Response | None:
    """`/search/track` for a Search query; None for any other query (it isn't Search's)."""
    query = request.url.params.get("q")
    if query == SEARCH_TERM:
        data = [_track(*t) for t in SEARCH_TRACKS]
        return httpx.Response(200, json={"data": data, "total": len(data)})
    if query == PICK_TERM:
        data = [_track(*t) for t in PICK_TRACKS]
        return httpx.Response(200, json={"data": data, "total": len(data)})
    if query == NOTHING_TERM:
        return httpx.Response(200, json={"data": [], "total": 0})
    if query == FAILING_TERM:
        return httpx.Response(200, json={"error": {"message": "Quota limit exceeded"}})
    return None


def track(path: str) -> httpx.Response | None:
    """`/track/{id}` for a Search track; None for any other path."""
    found = re.fullmatch(r"/track/(\d+)", path)
    if found is None:
        return None
    by_id = {t[0]: t for t in [*SEARCH_TRACKS, *PICK_TRACKS]}
    hit = by_id.get(int(found.group(1)))
    if hit is None:
        return httpx.Response(200, json={"error": {"message": "no data", "code": 800}})
    return httpx.Response(200, json=_track(*hit))
