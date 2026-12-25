"""Find Release: searching MusicBrainz and Deezer for an album's Release, ranked by fit, and
reading a pasted release link. Used by the Library's Find Release and the importer's Incoming
albums; linking itself is `bears.core.library.set_hand_link`.

Both searches are fielded (album artist + album), run side by side, and a source that fails is
named in `failed` instead of failing the search. iTunes is never asked (ticket 02 point 3)."""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from bears.core import http
from bears.core.metadata_apis import deezer, musicbrainz

logger = logging.getLogger(__name__)

SOURCE_NAMES = {"musicbrainz": "MusicBrainz", "deezer": "Deezer"}
RELEASE_PAGES = {
    "musicbrainz": "https://musicbrainz.org/release/{}",
    "deezer": "https://www.deezer.com/album/{}",
}
_MB_LIMIT = 25


@dataclass(frozen=True)
class ReleaseResult:
    source: str  # "musicbrainz" | "deezer"
    release_id: str
    url: str
    title: str | None
    artist: str | None
    date: str | None  # Deezer's search gives none
    country: str | None  # MusicBrainz only
    format: str | None  # MusicBrainz only: "CD", "2×CD", "CD + DVD"
    track_count: int | None
    status: str | None  # MusicBrainz only: "Official", "Bootleg", ...
    type: str | None
    cover_url: str | None = None  # Deezer only: MusicBrainz's is the Cover Art Archive's


@dataclass
class SearchOutcome:
    results: list[ReleaseResult] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)  # one plain sentence per failed source


# --- Queries ----------------------------------------------------------------------------------


def _phrase(value: str) -> str:
    """A quoted phrase for MusicBrainz's Lucene syntax and Deezer's advanced search."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _fielded(fields: dict[str, str], joiner: str) -> str:
    return joiner.join(f"{name}:{_phrase(value)}" for name, value in fields.items() if value)


def musicbrainz_query(artist: str, album: str) -> str:
    return _fielded({"artist": artist, "release": album}, " AND ")


def deezer_query(artist: str, album: str) -> str:
    return _fielded({"artist": artist, "album": album}, " ")


# --- Reading the replies ----------------------------------------------------------------------


def _credit(credits: list[dict] | None) -> str | None:
    if not credits:
        return None
    return "".join(f"{c.get('name', '')}{c.get('joinphrase', '')}" for c in credits) or None


def _format(media: list[dict] | None) -> str | None:
    """`2×CD`, `CD + DVD`: each format with how many media have it, in order."""
    counts: dict[str, int] = {}
    for medium in media or []:
        name = medium.get("format")
        if name:
            counts[name] = counts.get(name, 0) + 1
    if not counts:
        return None
    return " + ".join(f"{n}×{name}" if n > 1 else name for name, n in counts.items())


def _musicbrainz_results(body: dict) -> list[ReleaseResult]:
    return [
        ReleaseResult(
            source="musicbrainz",
            release_id=r["id"],
            url=RELEASE_PAGES["musicbrainz"].format(r["id"]),
            title=r.get("title"),
            artist=_credit(r.get("artist-credit")),
            date=r.get("date") or None,
            country=r.get("country") or None,
            format=_format(r.get("media")),
            track_count=r.get("track-count"),
            status=r.get("status"),
            type=(r.get("release-group") or {}).get("primary-type"),
        )
        for r in body.get("releases") or []
        if r.get("id")
    ]


def _deezer_results(body: dict) -> list[ReleaseResult]:
    return [
        ReleaseResult(
            source="deezer",
            release_id=str(a["id"]),
            url=RELEASE_PAGES["deezer"].format(a["id"]),
            title=a.get("title"),
            artist=(a.get("artist") or {}).get("name"),
            date=a.get("release_date") or None,
            country=None,
            format=None,
            track_count=a.get("nb_tracks"),
            status=None,
            type=a.get("record_type"),
            cover_url=a.get("cover_xl") or a.get("cover_big") or a.get("cover_medium"),
        )
        for a in body.get("data") or []
        if a.get("id") is not None
    ]


# --- Ranking ----------------------------------------------------------------------------------


def _year(date: str | None) -> int | None:
    match = re.match(r"\d{4}", date or "")
    return int(match.group()) if match else None


def rank(results: list[ReleaseResult], file_count: int, year: int | None) -> list[ReleaseResult]:
    """Best fit first: a Release with at least as many tracks as the album has files, the
    closest track count, the date closest to the files' year, then Official. Ties keep the
    sources' own order."""

    def fit(item: tuple[int, ReleaseResult]) -> tuple:
        order, result = item
        count = result.track_count
        too_short = count is None or count < file_count
        count_gap = abs(count - file_count) if count is not None else float("inf")
        release_year = _year(result.date)
        known = release_year is not None and year is not None
        year_gap = abs(release_year - year) if known else float("inf")
        return (too_short, count_gap, year_gap, result.status != "Official", order)

    return [r for _, r in sorted(enumerate(results), key=fit)]


# --- Searching --------------------------------------------------------------------------------


def failure_text(source: str, exc: BaseException) -> str:
    """A failed call to `source`, for the user."""
    name = SOURCE_NAMES[source]
    if isinstance(exc, http.ServiceBusy):
        return f"{name} is busy, try again."
    return f"Couldn't search {name}."


async def search_source(source: str, artist: str, album: str) -> list[ReleaseResult]:
    """One source's Releases for album artist + album, in its own order. Raises when the
    source fails or answers with something unexpected."""
    searches: dict[str, tuple[Callable[[], Awaitable[dict]], Callable[[dict], list]]] = {
        "musicbrainz": (
            lambda: musicbrainz.search_releases(musicbrainz_query(artist, album), _MB_LIMIT),
            _musicbrainz_results,
        ),
        "deezer": (lambda: deezer.search_album(deezer_query(artist, album)), _deezer_results),
    }
    fetch, parse = searches[source]
    return parse(await fetch())


async def search(artist: str, album: str, file_count: int, year: int | None) -> SearchOutcome:
    """Both sources' Releases for album artist + album, ranked against the album's files. Runs
    as calls the user is waiting on."""
    outcome = SearchOutcome()
    if not (artist or album):
        return outcome
    with http.user_waiting():
        replies = await asyncio.gather(
            *(search_source(source, artist, album) for source in SOURCE_NAMES),
            return_exceptions=True,
        )
    found: list[ReleaseResult] = []
    for source, reply in zip(SOURCE_NAMES, replies, strict=True):
        if isinstance(reply, BaseException):
            logger.warning("release search at %s failed: %s", source, http.describe_error(reply))
            outcome.failed.append(failure_text(source, reply))
            continue
        found += reply
    outcome.results = rank(found, file_count, year)
    return outcome


# --- A pasted link ----------------------------------------------------------------------------

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_MB_URL = re.compile(
    rf"^(?:https?://)?(?:[a-z]+\.)?musicbrainz\.org/release/({_UUID})(?:[/?#].*)?$"
)
_MB_ID = re.compile(rf"^({_UUID})$")
_DEEZER_URL = re.compile(
    r"^(?:https?://)?(?:www\.)?deezer\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?album/(\d+)(?:[/?#].*)?$",
    re.IGNORECASE,
)
_DEEZER_ID = re.compile(r"^(\d+)$")


def parse_release_ref(text: str) -> tuple[str, str] | None:
    """`(source, release id)` from a pasted MusicBrainz release URL or MBID, or a Deezer album
    URL or id; None when it's neither."""
    text = text.strip()
    for pattern, source in (
        (_MB_URL, "musicbrainz"),
        (_MB_ID, "musicbrainz"),
        (_DEEZER_URL, "deezer"),
        (_DEEZER_ID, "deezer"),
    ):
        match = pattern.match(text)
        if match:
            release_id = match.group(1)
            return source, release_id.lower() if source == "musicbrainz" else release_id
    return None
