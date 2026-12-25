"""The smoke check's fake Release sources (Find Release): MusicBrainz and Deezer answered offline
at the HTTP transport (`bears.core.http.set_transport`), so the app's real clients, parsing,
ranking and matching run. Test-only; `server.py` installs it.

Whatever is searched, each source finds one Release of COVERLESS_LIBRARY_TRACK's album "Hum":
its own track plus one more, so linking either adds exactly one Missing track (RELEASE_MISSING).
MusicBrainz also answers a lookup of `scenario.LINKED_MBID`, the Release LINKED_TRACK's file
names: its track plus LINKED_MISSING, whose recording LIBRARY_CANDIDATE carries.
An Incoming album's Release search for `scenario.INCOMING_ALBUM`'s album ("Long Notes") finds
INCOMING_ALBUM_MBID instead: its three files plus INCOMING_ALBUM_MISSING.
ListenBrainz is answered by `fake_listenbrainz.py`, and Deezer for Discovery's Search by
`fake_deezer.py`. Every other request goes out as before (the smoke run's Navidrome is
unreachable; the manual environment's `--offline` Bears still talks to its real Navidrome).
"""

import re

import httpx

from bears.tests.smoke import fake_deezer, fake_listenbrainz, scenario

MBID = "00000000-0000-4000-8000-00000000f00d"
DEEZER_ID = "4242"
RELEASE_MISSING = "Distant Hum"

_TAGS = scenario.COVERLESS_LIBRARY_TRACK.tags
_TRACKS = [(_TAGS.title, scenario.SECONDS), (RELEASE_MISSING, 200)]


INCOMING_ALBUM_MBID = "00000000-0000-4000-8000-0000000a1b0d"
INCOMING_ALBUM_MISSING = "Silent Drone"
_ALBUM_TAGS = scenario.INCOMING_ALBUM[0].tags
_ALBUM_TRACKS = [*(t.tags.title for t in scenario.INCOMING_ALBUM), INCOMING_ALBUM_MISSING]


def _mb_album_search() -> dict:
    return {
        "releases": [
            {
                "id": INCOMING_ALBUM_MBID,
                "title": _ALBUM_TAGS.album,
                "status": "Official",
                "date": "2019-09-09",
                "country": "XW",
                "artist-credit": [{"name": _ALBUM_TAGS.artist}],
                "release-group": {"primary-type": "Album"},
                "track-count": len(_ALBUM_TRACKS),
                "media": [{"format": "Digital Media", "track-count": len(_ALBUM_TRACKS)}],
            }
        ]
    }


def _mb_album_lookup() -> dict:
    return {
        "id": INCOMING_ALBUM_MBID,
        "title": _ALBUM_TAGS.album,
        "status": "Official",
        "date": "2019-09-09",
        "artist-credit": [{"name": _ALBUM_TAGS.artist, "joinphrase": ""}],
        "release-group": {"primary-type": "Album"},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"smoke-album-track-{n}",
                        "position": n,
                        "title": title,
                        "length": scenario.SECONDS * 1000,
                        "artist-credit": [{"name": _ALBUM_TAGS.artist}],
                        "recording": {"id": f"smoke-album-recording-{n}"},
                    }
                    for n, title in enumerate(_ALBUM_TRACKS, start=1)
                ],
            }
        ],
    }


def _mb_search() -> dict:
    return {
        "releases": [
            {
                "id": MBID,
                "title": _TAGS.album,
                "status": "Official",
                "date": "2020-05-01",
                "country": "XW",
                "artist-credit": [{"name": _TAGS.artist}],
                "release-group": {"primary-type": "Album"},
                "track-count": len(_TRACKS),
                "media": [{"format": "Digital Media", "track-count": len(_TRACKS)}],
            }
        ]
    }


def _mb_lookup() -> dict:
    return {
        "id": MBID,
        "title": _TAGS.album,
        "status": "Official",
        "date": "2020-05-01",
        "release-group": {"primary-type": "Album"},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"smoke-track-{n}",
                        "position": n,
                        "title": title,
                        "length": seconds * 1000,
                        "artist-credit": [{"name": _TAGS.artist}],
                        "recording": {"id": f"smoke-recording-{n}"},
                    }
                    for n, (title, seconds) in enumerate(_TRACKS, start=1)
                ],
            }
        ],
    }


def _mb_linked_lookup() -> dict:
    tags = scenario.LINKED_TRACK.tags
    tracks = [
        (tags.title, "smoke-linked-recording-1"),
        (scenario.LINKED_MISSING, scenario.LINKED_MISSING_RECORDING),
    ]
    return {
        "id": scenario.LINKED_MBID,
        "title": tags.album,
        "status": "Official",
        "date": "2022-02-02",
        "release-group": {"primary-type": "Album"},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"smoke-linked-track-{n}",
                        "position": n,
                        "title": title,
                        "length": scenario.SECONDS * 1000,
                        "artist-credit": [{"name": tags.artist}],
                        "recording": {"id": recording},
                    }
                    for n, (title, recording) in enumerate(tracks, start=1)
                ],
            }
        ],
    }


def _deezer_album() -> dict:
    return {
        "id": int(DEEZER_ID),
        "title": f"{_TAGS.album} (Deluxe)",
        "nb_tracks": len(_TRACKS),
        "record_type": "album",
        "release_date": "2021-01-01",
        "artist": {"name": _TAGS.artist},
    }


def _deezer_tracks() -> dict:
    return {
        "data": [
            {
                "id": 9000 + n,
                "title": title,
                "duration": seconds,
                "track_position": n,
                "disk_number": 1,
                "artist": {"name": _TAGS.artist},
            }
            for n, (title, seconds) in enumerate(_TRACKS, start=1)
        ]
    }


def _reply(request: httpx.Request) -> httpx.Response | None:
    host, path = request.url.host, request.url.path
    if host == "musicbrainz.org":
        if path == "/ws/2/release":
            if _ALBUM_TAGS.album in request.url.params.get("query", ""):
                return httpx.Response(200, json=_mb_album_search())
            return httpx.Response(200, json=_mb_search())
        if path == f"/ws/2/release/{INCOMING_ALBUM_MBID}":
            return httpx.Response(200, json=_mb_album_lookup())
        if path == f"/ws/2/release/{MBID}":
            return httpx.Response(200, json=_mb_lookup())
        if path == f"/ws/2/release/{scenario.LINKED_MBID}":
            return httpx.Response(200, json=_mb_linked_lookup())
        return httpx.Response(404, json={"error": "Not Found"})
    if host == "api.deezer.com":
        if path == "/search/album":
            return fake_deezer.search_album(request) or httpx.Response(
                200, json={"data": [_deezer_album()], "total": 1}
            )
        if (found := fake_deezer.album(path)) is not None:
            return found
        if path == "/search/artist":
            return fake_deezer.search_artist(request)
        if (found := fake_deezer.artist(request)) is not None:
            return found
        if path == "/search/track":
            return fake_deezer.search_track(request) or fake_listenbrainz.deezer_search_track(
                request
            )
        if (found := fake_deezer.track(path)) is not None:
            return found
        if path == f"/album/{DEEZER_ID}":
            return httpx.Response(200, json=_deezer_album())
        if path == f"/album/{DEEZER_ID}/tracks":
            return httpx.Response(200, json=_deezer_tracks())
        if re.fullmatch(r"/album/\d+(/tracks)?", path):
            return httpx.Response(200, json={"error": {"message": "no data"}})
        return httpx.Response(404)
    if host == "api.listenbrainz.org":
        return fake_listenbrainz.reply(request)
    return None


class _FakeReleaseTransport(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self._real = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        reply = _reply(request)
        if reply is None:
            return await self._real.handle_async_request(request)
        await request.aread()
        return reply

    async def aclose(self) -> None:
        """Every client closes its transport on leaving `async with`; this one is shared by all
        of them for the life of the process, so it stays open."""


def release_transport() -> httpx.AsyncBaseTransport:
    return _FakeReleaseTransport()
