"""The smoke server's fake Deezer for Discovery's Search: what `fake_releases._reply` answers for a
Search query (`SEARCH_TERM`, `PICK_TERM`, `FAILING_TERM`: `/search/track`, `/search/album` and
`/search/artist`), for `/album/{ALBUM_ID}`, `/artist/{ARTIST_ID}` (+ `/top`, `/albums`) and for
`/track/{id}`. Every other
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


# Albums for `SEARCH_TERM`: the first is the Library's album (its card is In Library) and the one
# the album check opens; eight in all, so the Albums group has a "Show more".
ALBUM_ID = 8001
ALBUM_TITLE = _LIBRARY.album or ""
SEARCH_ALBUMS = [
    (ALBUM_ID, ALBUM_TITLE),
    *[(ALBUM_ID + n, f"Waveforms Vol. {n}") for n in range(1, 8)],
]
# The album page's tracks (Deezer id, title): the Library's track (In Library), then three no
# check has requested; the album check requests those three.
ALBUM_TRACKS = [
    (8101, _LIBRARY.title),
    *[(8101 + n, f"Ramp {n}") for n in range(1, 4)],
]


def _cover(album_id: int) -> str:
    server = fake_listenbrainz.PUBLIC_URL
    return f"{server}{fake_listenbrainz.COVERS_PATH}/release/deezer-{album_id}/front-250.jpg"


def _album(album_id: int, title: str) -> dict:
    return {
        "id": album_id,
        "title": title,
        "cover_medium": _cover(album_id),
        "record_type": "album",
        "release_date": "2024-03-01",
        "nb_tracks": len(ALBUM_TRACKS),
        "artist": {"id": ARTIST_ID, "name": ARTIST_NAME},
    }


def _album_track(deezer_id: int, title: str) -> dict:
    return _track(deezer_id, title, _LIBRARY.artist or "", ALBUM_TITLE, album_id=ALBUM_ID)


def search_album(request: httpx.Request) -> httpx.Response | None:
    """`/search/album` for a Search query; None for any other query (the Library's Find Release
    keeps its answer)."""
    query = request.url.params.get("q")
    if query == SEARCH_TERM:
        data = [_album(*a) for a in SEARCH_ALBUMS]
        return httpx.Response(200, json={"data": data, "total": len(data)})
    if query in (PICK_TERM, NOTHING_TERM):
        return httpx.Response(200, json={"data": [], "total": 0})
    if query == FAILING_TERM:
        return httpx.Response(200, json={"error": {"message": "Quota limit exceeded"}})
    return None


def album(path: str) -> httpx.Response | None:
    """`/album/{id}` for the album check's album; None for any other path."""
    if path != f"/album/{ALBUM_ID}":
        return None
    tracks = [_album_track(*t) for t in ALBUM_TRACKS]
    return httpx.Response(200, json=_album(ALBUM_ID, ALBUM_TITLE) | {"tracks": {"data": tracks}})


# The artist every fake Search track and album names (`_track`, `_album`): the Library's album
# artist (its picture is In Library). Artists for `SEARCH_TERM`: that one first (the one the artist
# check opens), eight in all, so the Artists group has a "Show more".
ARTIST_ID = 6001
ARTIST_NAME = _LIBRARY.artist or ""
SEARCH_ARTISTS = [
    (ARTIST_ID, ARTIST_NAME),
    *[(ARTIST_ID + n, f"Oscillator Tribute {n}") for n in range(1, 8)],
]
# The artist page's top songs: the first three Search tracks (the first In Library).
TOP_TRACKS = SEARCH_TRACKS[:3]
# The artist's discography (Deezer id, title, record type, release date), on two pages of
# Deezer's: the album check's album, another album, an EP, a single, and a compilation the page
# leaves out.
RELEASES = [
    [
        (ALBUM_ID, ALBUM_TITLE, "album", "2024-03-01"),
        (8201, "Sine Album", "album", "2019-06-01"),
        (8202, "Best of the Oscillators", "compile", "2025-01-01"),
    ],
    [(8203, "Triangle EP", "ep", "2021-02-01"), (8204, "Square Wave 1", "single", "2022-09-01")],
]


def search_artist(request: httpx.Request) -> httpx.Response:
    """`/search/artist`: `SEARCH_ARTISTS` for `SEARCH_TERM`, an error for `FAILING_TERM`, no hits
    for anything else (only Search asks for artists)."""
    query = request.url.params.get("q")
    if query == FAILING_TERM:
        return httpx.Response(200, json={"error": {"message": "Quota limit exceeded"}})
    found = SEARCH_ARTISTS if query == SEARCH_TERM else []
    data = [_artist(*a) for a in found]
    return httpx.Response(200, json={"data": data, "total": len(data)})


def _artist(artist_id: int, name: str) -> dict:
    server = fake_listenbrainz.PUBLIC_URL
    picture = f"{server}{fake_listenbrainz.COVERS_PATH}/release/artist-{artist_id}/front-250.jpg"
    return {"id": artist_id, "name": name, "picture_medium": picture, "nb_album": 5}


def artist(request: httpx.Request) -> httpx.Response | None:
    """`/artist/{ARTIST_ID}`, its `/top` and its `/albums` (two pages linked by `next`); an error
    body for any other artist; None for any other path."""
    path = request.url.path
    found = re.fullmatch(r"/artist/(\d+)(/top|/albums)?", path)
    if found is None:
        return None
    if int(found.group(1)) != ARTIST_ID:
        return httpx.Response(200, json={"error": {"message": "no data", "code": 800}})
    if found.group(2) is None:
        return httpx.Response(200, json=_artist(ARTIST_ID, ARTIST_NAME))
    if found.group(2) == "/top":
        data = [_track(*t) for t in TOP_TRACKS]
        return httpx.Response(200, json={"data": data, "total": len(data)})
    page = int(request.url.params.get("index", 0))
    body: dict = {
        "data": [
            _album(album_id, title) | {"record_type": kind, "release_date": date}
            for album_id, title, kind, date in RELEASES[page]
        ],
        "total": sum(map(len, RELEASES)),
    }
    if page == 0:
        body["next"] = f"https://api.deezer.com/artist/{ARTIST_ID}/albums?limit=100&index=1"
    return httpx.Response(200, json=body)


def _track(
    deezer_id: int,
    title: str,
    artist: str,
    album: str = "Waveforms",
    *,
    album_id: int | None = None,
) -> dict:
    album_id = deezer_id + 100 if album_id is None else album_id
    server = fake_listenbrainz.PUBLIC_URL
    return {
        "id": deezer_id,
        "title": title,
        "title_short": title,
        "title_version": "",
        "duration": 200 + deezer_id % 100,
        "preview": f"{server}{fake_listenbrainz.PREVIEWS_PATH}/{deezer_id}.mp3",
        "artist": {"id": ARTIST_ID, "name": artist},
        "album": {
            "id": album_id,
            "title": album,
            "cover_medium": _cover(album_id),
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
    deezer_id = int(found.group(1))
    by_id = {t[0]: _track(*t) for t in [*SEARCH_TRACKS, *PICK_TRACKS]}
    by_id |= {t[0]: _album_track(*t) for t in ALBUM_TRACKS}
    hit = by_id.get(deezer_id)
    if hit is None:
        return httpx.Response(200, json={"error": {"message": "no data", "code": 800}})
    return httpx.Response(200, json=hit)
