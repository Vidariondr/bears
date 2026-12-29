"""`scripts/readme-screenshots`: the README's screenshots, of a made-up library.

Seeds a throwaway library (made-up artists, generated plain covers, sine tones), an Incoming
album and a few single tracks, starts the real app on them with this module's fakes
(`showcase_server.py`: offline, like the smoke check's), and shoots three pages with
`scripts/screenshot`'s `shoot` into `docs/images/`: the Incoming album review (the hero, light
and dark), the Library and Discovery. Redo them whenever the UI changes. Never the maintainer's
real library: every artist, album and track here is invented, every cover a generated color.
"""

import json
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi.responses import Response
from playwright.sync_api import sync_playwright

from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags, write_tags
from bears.modules.importer.candidate_sources import (
    CandidateSource,
    CandidateSources,
    StepCallback,
)
from bears.modules.importer.schemas import TrackCandidate
from bears.tests.smoke import fake_listenbrainz
from bears.tests.smoke.__main__ import (
    DIST,
    REPO,
    STARTUP_TIMEOUT_S,
    _free_port,
    _request,
    _start_server,
    _stop,
)
from bears.tests.smoke.browser import launch_chromium, playwright_mismatch
from bears.tests.smoke.fake_listenbrainz import FakePlaylist, FakeTrack
from bears.tests.smoke.fake_sources import _data_url
from bears.tests.smoke.screenshot import shoot

OUT = REPO / "docs" / "images"
WIDTH = 1400
HEIGHT = 900
COVER_SIZE = 600


def cover_png(rgb: tuple[int, int, int], size: int = COVER_SIZE) -> bytes:
    """A plain generated cover: one color, with a darker band across its lower part."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    band = bytes(c * 3 // 5 for c in rgb)
    plain_row, band_row = b"\x00" + bytes(rgb) * size, b"\x00" + band * size
    rows = b"".join(
        band_row if size * 3 // 5 <= y < size * 4 // 5 else plain_row for y in range(size)
    )
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


@dataclass(frozen=True)
class Album:
    artist: str
    title: str
    year: int
    genre: str
    color: tuple[int, int, int]
    # (title, seconds) per track, in order.
    tracks: tuple[tuple[str, int], ...]
    extension: str = "mp3"
    # The Release's tracks the library has no file of: its Missing tracks.
    missing: tuple[tuple[str, int], ...] = ()

    @property
    def mbid(self) -> str:
        """Its Release's id, which its library files are tagged with: the Library shows the
        album linked."""
        return f"7a3c0000-0000-4000-8000-{zlib.crc32(self.title.encode()):012d}"

    def folder(self) -> str:
        return f"{self.artist}/{self.title}"

    def filename(self, number: int, title: str) -> str:
        return f"{number:02d} - {title}.{self.extension}"


LIBRARY = (
    Album(
        "Marrow & Pine",
        "Low Country Hours",
        2021,
        "Folk",
        (0xB8, 0x8A, 0x4E),
        (
            ("Porch Light", 214),
            ("Gravel Roads", 187),
            ("The Long Field", 243),
            ("Kettle Song", 165),
            ("Harvest Moon Again", 229),
            ("Low Country Hours", 301),
        ),
    ),
    Album(
        "The Velvet Ferns",
        "Greenhouse Static",
        2019,
        "Indie Rock",
        (0x5E, 0x8C, 0x6A),
        (
            ("Glasshouse", 198),
            ("Static Bloom", 176),
            ("Overgrown", 221),
            ("Fern Gully Nights", 204),
            ("Condensation", 257),
        ),
    ),
    Album(
        "Ida Kessler",
        "Paper Lanterns",
        2023,
        "Singer-Songwriter",
        (0xC9, 0x6F, 0x5B),
        (
            ("Paper Lanterns", 232),
            ("Winter Coat", 189),
            ("Letters to Nobody", 247),
            ("Small Hours", 211),
        ),
        missing=(("Moth Season", 226),),
    ),
    Album(
        "Northbound Static",
        "Signal Fires",
        2018,
        "Post-Rock",
        (0x4F, 0x6D, 0x8F),
        (
            ("Beacon", 412),
            ("Signal Fires", 498),
            ("Coastline at Dusk", 377),
            ("We Kept the Lights On", 521),
        ),
        extension="flac",
    ),
    Album(
        "Cassia Moon",
        "Tidewater",
        2022,
        "Dream Pop",
        (0x8E, 0x76, 0xA8),
        (
            ("Tidewater", 238),
            ("Sea Glass", 201),
            ("Undertow", 226),
            ("Halflight", 193),
            ("Salt in the Air", 264),
        ),
    ),
    Album(
        "Halden Brook Trio",
        "Late Set",
        2016,
        "Jazz",
        (0x3E, 0x3A, 0x36),
        (
            ("Last Call Blues", 356),
            ("Blue Room", 402),
            ("Brook's Waltz", 318),
            ("Late Set", 444),
        ),
        extension="flac",
    ),
)

# Dropped into the import folder as one folder, tagged without its year: the album search finds
# its Release, which adds the year and the MusicBrainz ids.
INCOMING = Album(
    "Wren Hollow",
    "Fieldnotes",
    2024,
    "Folk",
    (0xD9, 0xA4, 0x41),
    (
        ("Morning Survey", 203),
        ("Fieldnotes", 236),
        ("Lapwing", 188),
        ("Hedgerow Hymn", 251),
        ("Dusk Count", 274),
    ),
)
INCOMING_FOLDER = f"{INCOMING.artist} - {INCOMING.title}"
# Every Release MusicBrainz knows here, by id.
RELEASES = {album.mbid: album for album in (*LIBRARY, INCOMING)}
# Directly in the import folder: single tracks below the album.
SINGLES = (
    ("Juniper Vale", "Copper Sky", 219),
    ("Okoro Sound System", "Heatwave Dub", 287),
)

USERNAME = "bear-listener"


def _mbid(n: int) -> str:
    return f"7a3c0000-0000-4000-8000-{n:012d}"


def _lb_track(n: int, title: str, artist: str, seconds: int) -> FakeTrack:
    return FakeTrack(
        title=title,
        artist=artist,
        album=f"{title} (Single)",
        seconds=seconds,
        recording_mbid=_mbid(1000 + n),
        cover=_mbid(2000 + n),
    )


_EXPLORATION = (
    _lb_track(1, "Sea Glass", "Cassia Moon", 201),
    _lb_track(2, "Amber Signal", "Lowlight Parade", 224),
    _lb_track(3, "Saltmarsh", "The Wading Birds", 251),
    _lb_track(4, "Orchard in Snow", "Hessa Lind", 197),
    _lb_track(5, "Night Ferry", "Polar Coast", 268),
    _lb_track(6, "Glasshouse", "The Velvet Ferns", 198),
    _lb_track(7, "Long Division", "Arcadia Lines", 233),
    _lb_track(8, "Thimble", "Moth & Lantern", 182),
    _lb_track(9, "Weathervane", "Hessa Lind", 215),
    _lb_track(10, "Copperhead Road Trip", "The Dust Choir", 246),
)
PLAYLISTS = (
    FakePlaylist(
        _mbid(1),
        "weekly-exploration",
        "2026-12-20T23:13:00.000000+00:00",
        f"Weekly Exploration for {USERNAME}, week of 2026-12-21 Mon",
        _EXPLORATION,
    ),
    FakePlaylist(
        _mbid(2),
        "weekly-exploration",
        "2026-12-13T23:13:00.000000+00:00",
        f"Weekly Exploration for {USERNAME}, week of 2026-12-14 Mon",
        (
            _lb_track(11, "Riverine", "Tamsin Ode", 230),
            _lb_track(12, "Blue Hour Radio", "Lowlight Parade", 205),
            _lb_track(13, "Kestrel", "The Wading Birds", 219),
            _lb_track(14, "Ink & Water", "Moth & Lantern", 241),
        ),
    ),
    FakePlaylist(
        _mbid(3),
        "weekly-jams",
        "2026-12-20T23:07:00.000000+00:00",
        f"Weekly Jams for {USERNAME}, week of 2026-12-21 Mon",
        (
            _lb_track(15, "Porch Light", "Marrow & Pine", 214),
            _lb_track(16, "Beacon", "Northbound Static", 412),
            _lb_track(17, "Undertow", "Cassia Moon", 226),
            _lb_track(18, "Winter Coat", "Ida Kessler", 189),
        ),
    ),
    FakePlaylist(
        _mbid(4),
        "daily-jams",
        "2026-12-21T23:03:00.000000+00:00",
        f"Daily Jams for {USERNAME}, 2026-12-22 Tue",
        (
            _lb_track(19, "Blue Room", "Halden Brook Trio", 402),
            _lb_track(20, "Overgrown", "The Velvet Ferns", 221),
            _lb_track(21, "Paper Lanterns", "Ida Kessler", 232),
            _lb_track(22, "Tidewater", "Cassia Moon", 238),
        ),
    ),
    FakePlaylist(
        _mbid(5),
        "daily-jams",
        "2026-12-20T23:03:00.000000+00:00",
        f"Daily Jams for {USERNAME}, 2026-12-21 Mon",
        (
            _lb_track(23, "Gravel Roads", "Marrow & Pine", 187),
            _lb_track(24, "Signal Fires", "Northbound Static", 498),
        ),
    ),
)
# The Playlist page shot: the newest Weekly Exploration.
SHOWN_PLAYLIST = PLAYLISTS[0]

# Cover Art Archive images: one generated color per release.
_PALETTE = (
    (0xB8, 0x8A, 0x4E),
    (0x5E, 0x8C, 0x6A),
    (0xC9, 0x6F, 0x5B),
    (0x4F, 0x6D, 0x8F),
    (0x8E, 0x76, 0xA8),
    (0x6B, 0x8A, 0x8C),
    (0xA8, 0x5C, 0x7A),
    (0x7D, 0x8E, 0x4F),
)


def archive_cover_png(release: str) -> bytes:
    """A Release's own cover where it has one, else a color picked by its id."""
    if release in RELEASES:
        return cover_png(RELEASES[release].color, 250)
    return cover_png(_PALETTE[zlib.crc32(release.encode()) % len(_PALETTE)], 250)


async def archive_cover(release: str, name: str) -> Response:
    return Response(content=archive_cover_png(release), media_type="image/png")


# --- Seeding ---------------------------------------------------------------------------------


def _tone(frequency: int, seconds: int, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration={seconds}",
            "-map_metadata", "-1", "-ac", "1", "-ar", "22050",
            *(["-b:a", "32k"] if dest.suffix == ".mp3" else []),
            str(dest),
        ],
        check=True,
    )  # fmt: skip


def _seed_album(album: Album, folder: Path, *, in_library: bool) -> None:
    """Library files carry their year and Release id; the Incoming album's lack both."""
    for number, (title, seconds) in enumerate(album.tracks, start=1):
        dest = folder / album.filename(number, title)
        _tone(220 + 40 * number, seconds, dest)
        write_tags(
            dest,
            TrackTags(
                title=title,
                artist=album.artist,
                album_artist=album.artist,
                album=album.title,
                track=number,
                year=album.year if in_library else None,
                genre=(album.genre,),
                musicbrainz_albumid=album.mbid if in_library else None,
            ),
        )
    (folder / "cover.png").write_bytes(cover_png(album.color))


def seed(import_dir: Path, library_dir: Path) -> None:
    """Fill both (empty) folders: every LIBRARY album in the library; the INCOMING album as one
    folder and the SINGLES directly in the import folder."""
    for album in LIBRARY:
        _seed_album(album, library_dir / album.folder(), in_library=True)
    _seed_album(INCOMING, import_dir / INCOMING_FOLDER, in_library=False)
    for number, (artist, title, seconds) in enumerate(SINGLES):
        dest = import_dir / f"{artist} - {title}.mp3"
        _tone(300 + 50 * number, seconds, dest)
        write_tags(dest, TrackTags(title=title, artist=artist))


def incoming_count() -> int:
    return len(INCOMING.tracks) + len(SINGLES)


# --- The app's fakes (showcase_server.py) ----------------------------------------------------


class ShowcaseIdentify(CandidateSource):
    """The stand-in for AcoustID: a tagged file is identified as what its tags say, with its
    album's cover (a single track gets a generated one)."""

    name = "showcase identify"

    async def _identify(self, path: Path, on_step: StepCallback) -> list[TrackCandidate]:
        try:
            tags = read_tags(path)
        except UnsupportedTagFormatError:
            return []
        if not (tags.artist and tags.title):
            return []
        is_album = tags.album == INCOMING.title
        cover = cover_png(INCOMING.color if is_album else (0x6B, 0x8A, 0x8C), 300)
        values = {**tags.as_dict(), "album_artist": tags.album_artist or tags.artist}
        if is_album:
            values["year"] = INCOMING.year
        return [
            TrackCandidate(
                source="acoustid+musicbrainz",
                confidence=0.95,
                cover_url=_data_url(cover),
                **values,
            )
        ]


def candidate_sources() -> CandidateSources:
    return CandidateSources(identify=(ShowcaseIdentify(),), match_search=(), manual_search=())


def _mb_release(album: Album, *, with_tracks: bool) -> dict:
    release: dict = {
        "id": album.mbid,
        "title": album.title,
        "status": "Official",
        "date": f"{album.year}-04-12",
        "country": "XW",
        "artist-credit": [{"name": album.artist, "joinphrase": ""}],
        "release-group": {"primary-type": "Album"},
    }
    every = (*album.tracks, *album.missing)
    if not with_tracks:
        return release | {
            "track-count": len(every),
            "media": [{"format": "Digital Media", "track-count": len(every)}],
        }
    tracks = [
        {
            "id": f"{album.mbid[:-4]}{n:04d}",
            "position": n,
            "title": title,
            "length": seconds * 1000,
            "artist-credit": [{"name": album.artist}],
            "recording": {"id": f"{album.mbid[:-5]}r{n:04d}"},
        }
        for n, (title, seconds) in enumerate(every, start=1)
    ]
    return release | {"media": [{"position": 1, "format": "Digital Media", "tracks": tracks}]}


def reply(request: httpx.Request) -> httpx.Response:
    """Every outbound request, answered here: nothing leaves the machine."""
    host, path = request.url.host, request.url.path
    if host == "musicbrainz.org":
        if path == "/ws/2/release":
            query = request.url.params.get("query", "")
            found = [a for a in RELEASES.values() if a.title in query]
            releases = [_mb_release(a, with_tracks=False) for a in found]
            return httpx.Response(200, json={"releases": releases})
        album = RELEASES.get(path.removeprefix("/ws/2/release/"))
        if album is not None:
            return httpx.Response(200, json=_mb_release(album, with_tracks=True))
        return httpx.Response(404, json={"error": "Not Found"})
    if host == "api.listenbrainz.org":
        return fake_listenbrainz.reply(request, PLAYLISTS, USERNAME)
    if host == "api.deezer.com":
        return httpx.Response(200, json={"data": [], "total": 0})
    return httpx.Response(404)


class ShowcaseTransport(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        return reply(request)

    async def aclose(self) -> None:
        """Shared by every client for the life of the process (like the smoke check's)."""


# --- The shots -------------------------------------------------------------------------------


def _wait_until_ready(base_url: str, server: subprocess.Popen) -> None:
    """Up, every Incoming track matched, Discovery holding PLAYLISTS, and the Library scanned
    with every tracklist in."""
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("the app exited during startup")
        try:
            _request(f"{base_url}/api/importer/rescan", "POST")
            rows = json.loads(_request(f"{base_url}/api/importer/pending"))
            if len(rows) == incoming_count() and all(r["status"] == "needs_review" for r in rows):
                break
        except OSError:
            pass  # not listening yet
        time.sleep(0.25)
    else:
        raise RuntimeError(f"the Incoming tracks weren't matched within {STARTUP_TIMEOUT_S}s")
    _request(f"{base_url}/api/settings/discovery.listenbrainz_username", "PUT", {"value": USERNAME})
    _request(f"{base_url}/api/discovery/refresh", "POST")
    while time.monotonic() < deadline:
        home = json.loads(_request(f"{base_url}/api/discovery/rows"))
        if not home["checking"] and sum(len(r["playlists"]) for r in home["rows"]) == len(
            PLAYLISTS
        ):
            break
        time.sleep(0.25)
    else:
        raise RuntimeError(f"Discovery didn't store the Playlists within {STARTUP_TIMEOUT_S}s")
    # The Library's tracklists come one Release at a time, at MusicBrainz's pace.
    while time.monotonic() < deadline:
        scan = json.loads(_request(f"{base_url}/api/library/scan"))
        if scan["first_scan_done"] and not scan["running"] and scan["tracklists"] is None:
            return
        time.sleep(0.25)
    raise RuntimeError(f"the Library's tracklists weren't all in within {STARTUP_TIMEOUT_S}s")


def _shots(base_url: str) -> tuple[tuple[str, str, str | None, bool], ...]:
    """(file name, path, what to click first, whether a dark version too) per shot."""
    home = json.loads(_request(f"{base_url}/api/discovery/rows"))
    playlist = next(
        p["id"] for r in home["rows"] for p in r["playlists"] if p["mbid"] == SHOWN_PLAYLIST.mbid
    )
    return (
        ("incoming-album", "/importer", "[data-album-heading]", True),
        # The album with a Missing track, opened.
        ("library", "/library", f'button:has-text("{LIBRARY[2].title}")', False),
        ("discovery", f"/discovery/playlists/{playlist}", None, False),
    )


def main() -> int:
    mismatch = playwright_mismatch()
    if mismatch:
        print(f"readme-screenshots: {mismatch}", file=sys.stderr)
        return 2
    if not (DIST / "index.html").is_file():
        print(f"readme-screenshots: no frontend build at {DIST}; run `pnpm build` in frontend/")
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    failed = 0
    with tempfile.TemporaryDirectory(prefix="bears-showcase-") as tmp:
        work = Path(tmp)
        for folder in ("import", "library", "downloads"):
            (work / folder).mkdir()
        seed(work / "import", work / "library")
        port = _free_port()
        base_url = f"http://127.0.0.1:{port}"
        server = _start_server(
            work,
            port,
            server_module="bears.tests.smoke.showcase_server",
            # Any key: the Importer's "Song recognition isn't set up" notice stays out of the
            # shot, and the identify stand-in answers in AcoustID's place.
            settings={"BEARS_ACOUSTID_USER_KEY": "showcase"},
        )
        try:
            _wait_until_ready(base_url, server)
            with sync_playwright() as p:
                browser = launch_chromium(p)
                for name, path, click, both in _shots(base_url):
                    for dark in (False, True) if both else (False,):
                        suffix = ("-dark" if dark else "-light") if both else ""
                        out = OUT / f"{name}{suffix}.png"
                        print(f"{path} → {out.relative_to(REPO)}")
                        problems = shoot(
                            browser, base_url + path, out, WIDTH, HEIGHT, dark=dark, click=click
                        )
                        for problem in problems:
                            print(f"  ✗ {problem}")
                        failed += bool(problems)
                browser.close()
        finally:
            _stop(server)
        if failed:
            print((work / "server.log").read_text()[-4000:])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
