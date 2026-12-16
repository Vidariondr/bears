"""The smoke check's fake Candidate sources: deterministic and offline, so the browser checks can
expect exact results. Test-only; the smoke launcher swaps them in with `set_candidate_sources`.

The rules:
- **Identify** (the stand-in for AcoustID): a file whose tags have an artist and a title gets one
  confident Candidate (0.95) copying its tags, with the "identify" cover. Any other file gets
  none.
- **Match search** (the stand-in for iTunes/Deezer during matching): any query gets one weak
  Candidate (0.4) titled after the query, by "Fake Search", with the "search" cover. A query
  containing "voice memo" gets none, so an untagged "voice memo …" file ends up with **no match
  found**.
- **Manual search** (the review page's search box): any text gets the same two Candidates,
  "Searched Song" and "Another Searched Song" by "Search Result Band". A query containing "no art"
  instead gets one Candidate, "Coverless Song", whose cover fails to load (like a Cover Art Archive
  release with no art), so the "no cover" placeholder must take its place.

So a tagged track ends up with two Candidates (its own tags first, then the weak search hit)
whose covers differ, and an untagged one with a junk filename gets only the weak search hit
(plus the importer's own filename/tags fallbacks). Covers are PNG data URLs, each its own size so
the cover caption's resolution tells them apart, and `fetch_cover` stands in for downloading them:
no network.
"""

import base64
import struct
import zlib
from pathlib import Path

from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags
from bears.modules.importer.candidate_sources import (
    CandidateSource,
    CandidateSources,
    StepCallback,
)
from bears.modules.importer.schemas import TrackCandidate


def solid_png(rgb: tuple[int, int, int], size: int) -> bytes:
    """A square PNG of one color, built by hand (no Pillow)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" + bytes(rgb) * size  # filter byte, then the pixels
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(row * size, 9))
        + chunk(b"IEND", b"")
    )


def _data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


IDENTIFY_COVER_PNG = solid_png((0xC8, 0x55, 0x3D), 600)
IDENTIFY_COVER = _data_url(IDENTIFY_COVER_PNG)
SEARCH_COVER = _data_url(solid_png((0x2A, 0x7F, 0x62), 300))
MANUAL_SEARCH_COVER = _data_url(solid_png((0x3D, 0x5A, 0x80), 500))


async def fetch_cover(url: str) -> bytes:
    """Accept's cover download, offline: decodes the data URLs above."""
    prefix = "data:image/png;base64,"
    if not url.startswith(prefix):
        raise RuntimeError(f"the smoke check never fetches real URLs: {url}")
    return base64.b64decode(url.removeprefix(prefix))


# Not an image, so the browser fails to load it, without a network request.
BROKEN_COVER = "data:image/png;base64,bm90IGFuIGltYWdl"


class FakeIdentify(CandidateSource):
    name = "fake identify"

    async def _identify(self, path: Path, on_step: StepCallback) -> list[TrackCandidate]:
        try:
            tags = read_tags(path)
        except UnsupportedTagFormatError:
            tags = TrackTags()
        if not (tags.artist and tags.title):
            return []
        return [
            TrackCandidate(
                source="fake-identify",
                confidence=0.95,
                cover_url=IDENTIFY_COVER,
                **{**tags.as_dict(), "album_artist": tags.album_artist or tags.artist},
            )
        ]


class FakeMatchSearch(CandidateSource):
    name = "fake match search"

    async def _search(self, query: str, limit: int, on_step: StepCallback) -> list[TrackCandidate]:
        if "voice memo" in query.lower():
            return []
        candidate = TrackCandidate(
            source="fake-search",
            confidence=0.4,
            title=query,
            artist="Fake Search",
            album="Search Hits",
            album_artist="Fake Search",
            cover_url=SEARCH_COVER,
        )
        return [candidate][:limit]


MANUAL_SEARCH_RESULTS = (
    TrackCandidate(
        source="fake-manual-search",
        confidence=0.6,
        title="Searched Song",
        artist="Search Result Band",
        album="Results Album",
        album_artist="Search Result Band",
        track=1,
        cover_url=MANUAL_SEARCH_COVER,
    ),
    TrackCandidate(
        source="fake-manual-search",
        confidence=0.5,
        title="Another Searched Song",
        artist="Search Result Band",
        album="Results Album",
        album_artist="Search Result Band",
        track=2,
        cover_url=MANUAL_SEARCH_COVER,
    ),
)

COVERLESS_RESULT = TrackCandidate(
    source="fake-manual-search",
    confidence=0.6,
    title="Coverless Song",
    artist="Search Result Band",
    album="Bare Album",
    album_artist="Search Result Band",
    cover_url=BROKEN_COVER,
)


class FakeManualSearch(CandidateSource):
    name = "fake manual search"

    async def _search(self, query: str, limit: int, on_step: StepCallback) -> list[TrackCandidate]:
        if "no art" in query.lower():
            return [COVERLESS_RESULT.model_copy()][:limit]
        return [c.model_copy() for c in MANUAL_SEARCH_RESULTS[:limit]]


def smoke_candidate_sources() -> CandidateSources:
    return CandidateSources(
        identify=(FakeIdentify(),),
        match_search=(FakeMatchSearch(),),
        manual_search=(FakeManualSearch(),),
    )
