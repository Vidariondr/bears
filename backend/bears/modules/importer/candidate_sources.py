"""Candidate sources (see GLOSSARY.md) behind one interface.

A source offers `search(query, limit)` and/or `identify(path)`, each returning Candidates. An
operation a source doesn't support returns [], so callers never special-case a source. Neither
operation ever raises: a network error, a bad response or an unconfigured source yields [] and a
logged warning, so a source can never put an Incoming track into the error state.

Which sources the importer asks, and for what, is decided in one place: `CandidateSources`,
read through `get_candidate_sources()` and replaceable with `set_candidate_sources()` (tests and
the browser smoke check swap in fakes that way). The thin HTTP clients stay in
`bears.core.metadata_apis`; each adapter here takes its client as a constructor argument."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from bears.config import settings
from bears.core import http
from bears.core.metadata_apis import acoustid as acoustid_api
from bears.core.metadata_apis import coverartarchive
from bears.core.metadata_apis import deezer as deezer_api
from bears.core.metadata_apis import itunes as itunes_api
from bears.core.metadata_apis import musicbrainz as musicbrainz_api
from bears.core.tags import UnsupportedTagFormatError, read_tags
from bears.modules.importer.schemas import TrackCandidate

logger = logging.getLogger(__name__)

# Reports the matching step about to run (see PendingImportOut.matching_step). Only steps that
# actually run are reported, so a skipped one (e.g. AcoustID unconfigured) never shows up.
StepCallback = Callable[[str], Awaitable[None]]


async def no_step(_step: str) -> None:
    return None


class _StepReportFailed(Exception):
    """Carries a step callback's own failure past the source's never-raise guard: that callback
    commits to the database, and its failure belongs to the job, not to the source."""


def _guard_steps(on_step: StepCallback) -> StepCallback:
    async def guarded(step: str) -> None:
        try:
            await on_step(step)
        except Exception as exc:
            raise _StepReportFailed from exc

    return guarded


class CandidateSource:
    """Override `_search` and/or `_identify`; callers use `search` / `identify`."""

    name = "candidate source"

    async def search(
        self, query: str, limit: int, on_step: StepCallback = no_step
    ) -> list[TrackCandidate]:
        try:
            return await self._search(query, limit, _guard_steps(on_step))
        except _StepReportFailed as exc:
            raise exc.__cause__ from None
        except Exception as exc:
            logger.warning("%s search failed: %s", self.name, http.describe_error(exc))
            return []

    async def identify(self, path: Path, on_step: StepCallback = no_step) -> list[TrackCandidate]:
        try:
            return await self._identify(path, _guard_steps(on_step))
        except _StepReportFailed as exc:
            raise exc.__cause__ from None
        except Exception as exc:
            logger.warning(
                "%s identify failed for %s: %s", self.name, path, http.describe_error(exc)
            )
            return []

    async def _search(self, query: str, limit: int, on_step: StepCallback) -> list[TrackCandidate]:
        return []

    async def _identify(self, path: Path, on_step: StepCallback) -> list[TrackCandidate]:
        return []


def _parse_year(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value[:4])
    except ValueError:
        return None


@dataclass(frozen=True)
class _Credit:
    """An artist credit: the display string and the Separate artists (GLOSSARY.md) in it."""

    display: str | None = None
    names: tuple[str, ...] = ()


def _credit(credit: list[dict] | None) -> _Credit:
    """A MusicBrainz `artist-credit` (or AcoustID's `artists`, shaped the same): each credited name
    with its join phrase makes the display string, "Calvin Harris feat. Rihanna"."""
    names = tuple(c["name"] for c in credit or [] if c.get("name"))
    if not names:
        return _Credit()
    display = "".join(c.get("name", "") + (c.get("joinphrase") or "") for c in credit or [])
    return _Credit(display.strip(), names)


def _rank_confidence(rank: int) -> float:
    # iTunes/Deezer give no score of their own: the top hit gets 0.5, each later one a bit less.
    return 0.5 - 0.01 * rank


class ItunesSource(CandidateSource):
    name = "iTunes"

    def __init__(self, fetch: Callable[[str], Awaitable[dict]] = itunes_api.search) -> None:
        self._fetch = fetch

    async def _search(self, query: str, limit: int, on_step: StepCallback) -> list[TrackCandidate]:
        await on_step("itunes_search")
        response = await self._fetch(query)
        return [
            TrackCandidate(
                source="itunes",
                confidence=_rank_confidence(rank),
                title=item.get("trackName"),
                artist=item.get("artistName"),
                album=item.get("collectionName"),
                album_artist=item.get("collectionArtistName") or item.get("artistName"),
                track=item.get("trackNumber"),
                disc=item.get("discNumber"),
                year=_parse_year(item.get("releaseDate")),
                cover_url=itunes_api.high_res_artwork_url(item.get("artworkUrl100")),
            )
            for rank, item in enumerate((response.get("results") or [])[:limit])
        ]


class DeezerSource(CandidateSource):
    name = "Deezer"

    def __init__(self, fetch: Callable[[str], Awaitable[dict]] = deezer_api.search_track) -> None:
        self._fetch = fetch

    async def _search(self, query: str, limit: int, on_step: StepCallback) -> list[TrackCandidate]:
        await on_step("deezer_search")
        response = await self._fetch(query)
        candidates = []
        for rank, item in enumerate((response.get("data") or [])[:limit]):
            album = item.get("album") or {}
            artist = item.get("artist") or {}
            candidates.append(
                TrackCandidate(
                    source="deezer",
                    confidence=_rank_confidence(rank),
                    title=item.get("title"),
                    artist=artist.get("name"),
                    album=album.get("title"),
                    album_artist=(album.get("artist") or {}).get("name") or artist.get("name"),
                    deezer_album_id=str(album["id"]) if album.get("id") is not None else None,
                    cover_url=(
                        album.get("cover_xl")
                        or album.get("cover_big")
                        or album.get("cover_medium")
                        or album.get("cover")
                    ),
                )
            )
        return candidates


# How many Candidates one identified recording yields (one per distinct Release), and how many
# each recording of a manual MusicBrainz search does.
IDENTIFY_RELEASE_LIMIT = 5
SEARCH_RELEASE_LIMIT = 2
# Each later Release's Candidate is this much less confident, so the list keeps the rank order.
RELEASE_RANK_STEP = 0.01


@dataclass(frozen=True)
class _ReleaseTrack:
    """The recording's track on one Release: everything a Candidate proposes about the album."""

    release_id: str | None
    album: str | None
    # The Release's disambiguation comment ("Streaming release"), None when it has none.
    comment: str | None
    album_artist: _Credit
    date: str
    disc: int | None
    track: int | None
    releasetrackid: str | None
    status: str | None
    primary_type: str | None
    secondary_types: tuple[str, ...]

    @property
    def year(self) -> int | None:
        return _parse_year(self.date)

    @property
    def release_type(self) -> str | None:
        """None for a plain Album, otherwise its types: "Single", "Compilation", "EP · Live"."""
        types = list(self.secondary_types)
        if self.primary_type and self.primary_type != "Album":
            types.insert(0, self.primary_type)
        return " · ".join(types) or None


def _release_track(release: dict, recording_credit: _Credit) -> _ReleaseTrack:
    """A recording lookup (`inc=media`) lists, per medium, the recording's own tracks under
    "tracks" with a position; a recording search lists them under "track", numbered from the
    medium's "track-offset". If the recording is on the Release twice, the first one wins.
    The album artist is the Release's own credit; a search leaves that out when it is the
    recording's, so then it is the recording's."""
    disc = track = releasetrackid = None
    for medium in release.get("media") or []:
        tracks = medium.get("tracks") or medium.get("track") or []
        if not tracks:
            continue
        first = tracks[0]
        disc = medium.get("position")
        track = first.get("position")
        if track is None and medium.get("track-offset") is not None:
            track = medium["track-offset"] + 1
        releasetrackid = first.get("id")
        break
    group = release.get("release-group") or {}
    return _ReleaseTrack(
        release_id=release.get("id"),
        album=release.get("title"),
        comment=(release.get("disambiguation") or "").strip() or None,
        album_artist=_credit(release["artist-credit"])
        if release.get("artist-credit")
        else recording_credit,
        date=release.get("date") or "",
        disc=disc,
        track=track,
        releasetrackid=releasetrackid,
        status=release.get("status"),
        primary_type=group.get("primary-type"),
        secondary_types=tuple(group.get("secondary-types") or ()),
    )


def _same_title(a: str | None, b: str | None) -> bool:
    return " ".join((a or "").split()).casefold() == " ".join((b or "").split()).casefold()


def _rank_key(release: _ReleaseTrack, album_tag: str | None) -> tuple:
    """The file's own album first, then official non-compilation Albums, then the rest; each
    group earliest date first, undated last."""
    matches_file = bool(album_tag) and _same_title(release.album, album_tag)
    official_album = (
        release.status == "Official"
        and release.primary_type == "Album"
        and "Compilation" not in release.secondary_types
    )
    return (not matches_file, not official_album, not release.date, release.date)


def _release_candidates(
    *,
    source: str,
    confidence: float,
    title: str | None,
    credit: _Credit,
    recording_id: str | None,
    isrc: str | None = None,
    releases: list[dict],
    album_tag: str | None,
    limit: int,
) -> list[TrackCandidate]:
    """One Candidate per Release, ranked, with Releases that would write identical tags merged
    into the highest-ranked one; confidence steps down per rank so the list keeps this order."""
    ranked = sorted(
        (_release_track(r, credit) for r in releases), key=lambda r: _rank_key(r, album_tag)
    )
    kept: list[_ReleaseTrack] = []
    seen: set[tuple] = set()
    for release in ranked:
        tags = (
            release.album,
            release.comment,
            release.album_artist,
            release.year,
            release.disc,
            release.track,
        )
        if tags in seen:
            continue
        seen.add(tags)
        kept.append(release)
    return [
        TrackCandidate(
            source=source,
            confidence=confidence - RELEASE_RANK_STEP * rank,
            title=title,
            artist=credit.display,
            artists=list(credit.names),
            album=release.album,
            album_comment=release.comment,
            album_artist=release.album_artist.display,
            album_artists=list(release.album_artist.names),
            track=release.track,
            disc=release.disc,
            year=release.year,
            musicbrainz_trackid=recording_id,
            isrc=isrc,
            musicbrainz_releasetrackid=release.releasetrackid,
            musicbrainz_albumid=release.release_id,
            cover_url=coverartarchive.front_cover_url(release.release_id),
            release_type=release.release_type,
        )
        for rank, release in enumerate(kept[:limit])
    ]


def _artist_fields(credit: _Credit) -> dict:
    """A Candidate without a Release: the recording's credit stands for the album's too."""
    names = list(credit.names)
    return {
        "artist": credit.display,
        "artists": names,
        "album_artist": credit.display,
        "album_artists": names,
    }


class MusicBrainzSource(CandidateSource):
    # Only manual search asks MusicBrainz directly (automatic matching reaches it through
    # AcoustID), so this search reports no matching step.
    name = "MusicBrainz"

    def __init__(
        self, fetch: Callable[[str, int], Awaitable[dict]] = musicbrainz_api.search_recordings
    ) -> None:
        self._fetch = fetch

    async def _search(self, query: str, limit: int, on_step: StepCallback) -> list[TrackCandidate]:
        response = await self._fetch(query, limit)
        candidates = []
        for recording in (response.get("recordings") or [])[:limit]:
            credit = _credit(recording.get("artist-credit"))
            fields = {
                "source": "musicbrainz",
                "confidence": float(recording.get("score", 0)) / 100.0,
                "title": recording.get("title"),
            }
            isrcs = recording.get("isrcs") or []
            releases = recording.get("releases") or []
            if not releases:
                candidates.append(
                    TrackCandidate(
                        **fields,
                        **_artist_fields(credit),
                        musicbrainz_trackid=recording.get("id"),
                        isrc=isrcs[0] if isrcs else None,
                    )
                )
                continue
            # The search response already carries each Release's medium, track and type: no
            # extra request per recording. No album tag to prefer: the query is all there is.
            candidates.extend(
                _release_candidates(
                    **fields,
                    credit=credit,
                    recording_id=recording.get("id"),
                    isrc=isrcs[0] if isrcs else None,
                    releases=releases,
                    album_tag=None,
                    limit=SEARCH_RELEASE_LIMIT,
                )
            )
        return candidates


def _album_tag(path: Path) -> str | None:
    """The file's album tag, to rank its own Release first; None if the tags can't be read
    (WAVE/AIFF, a file mutagen doesn't recognize, or gone)."""
    try:
        return read_tags(path).album
    except (UnsupportedTagFormatError, OSError) as exc:
        logger.debug("no album tag to rank Releases by for %s: %s", path, exc)
        return None


class AcoustidSource(CandidateSource):
    """Fingerprints the file, looks it up on AcoustID, then asks MusicBrainz for the recording's
    Releases: one Candidate per Release (see `_release_candidates`)."""

    name = "AcoustID"

    def __init__(
        self,
        lookup_fingerprint: Callable[[str, int], Awaitable[dict]] = acoustid_api.lookup_fingerprint,
        lookup_recording: Callable[[str], Awaitable[dict]] = musicbrainz_api.lookup_recording,
        fingerprint_file: Callable[[Path], tuple[int, str]] = acoustid_api.fingerprint_file,
        album_tag: Callable[[Path], str | None] = _album_tag,
    ) -> None:
        self._lookup_fingerprint = lookup_fingerprint
        self._lookup_recording = lookup_recording
        self._fingerprint_file = fingerprint_file
        self._album_tag = album_tag

    async def _identify(self, path: Path, on_step: StepCallback) -> list[TrackCandidate]:
        if not settings.acoustid_api_key:
            logger.debug("AcoustID not configured, skipping fingerprint match for %s", path)
            return []

        await on_step("fingerprinting")
        try:
            duration, fingerprint = await asyncio.to_thread(self._fingerprint_file, path)
        except Exception as exc:
            logger.warning("fingerprinting failed for %s: %s", path, exc)
            return []

        await on_step("acoustid_lookup")
        try:
            response = await self._lookup_fingerprint(fingerprint, duration)
        except Exception as exc:
            logger.warning("AcoustID lookup failed: %s", http.describe_error(exc))
            return []

        # AcoustID often scores a fingerprint with no linked recording highest; it names nothing.
        linked = [r for r in response.get("results") or [] if r.get("recordings")]
        if not linked:
            logger.debug("AcoustID found no linked recording for %s", path)
            return []
        best = max(linked, key=lambda r: r.get("score", 0))
        recording = best["recordings"][0]
        mb_trackid = recording.get("id")

        # AcoustID's artists have MusicBrainz's credit shape; the lookup's own credit wins.
        credit = _credit(recording.get("artists"))
        fields = {
            "source": "acoustid+musicbrainz",
            "confidence": float(best.get("score", 0.0)),
            "title": recording.get("title"),
        }

        releases: list[dict] = []
        if mb_trackid:
            await on_step("musicbrainz_lookup")
            # A failed follow-up still leaves a usable Candidate, just without a Release.
            try:
                looked_up = await self._lookup_recording(mb_trackid)
                releases = looked_up.get("releases") or []
                if looked_up.get("artist-credit"):
                    credit = _credit(looked_up["artist-credit"])
            except Exception as exc:
                logger.warning(
                    "MusicBrainz lookup failed for %s: %s", mb_trackid, http.describe_error(exc)
                )
        if releases:
            return _release_candidates(
                **fields,
                credit=credit,
                recording_id=mb_trackid,
                releases=releases,
                album_tag=self._album_tag(path),
                limit=IDENTIFY_RELEASE_LIMIT,
            )

        # No Release to name: AcoustID's release group gives the album title alone, never an
        # album id (which would have to name the same Release).
        releasegroups = recording.get("releasegroups") or []
        return [
            TrackCandidate(
                **fields,
                album=releasegroups[0].get("title") if releasegroups else None,
                **_artist_fields(credit),
                musicbrainz_trackid=mb_trackid,
            )
        ]


# A looked-up recording's Candidates (`recording_candidates`) rank by where they're served, not
# by confidence; this only places them among the stored ones (below any identified hit).
LOOKED_UP_CONFIDENCE = 0.5


async def recording_candidates(
    mbid: str,
    path: Path,
    lookup_recording: Callable[[str], Awaitable[dict]] = musicbrainz_api.lookup_recording,
) -> list[TrackCandidate]:
    """MusicBrainz Candidates for one recording, by its id (a Discovery request's picked
    recording, issue 40): one per Release, ranked as AcoustID's are (`_release_candidates`, the
    file's album tag first), or one without a Release. [] when the lookup fails."""
    try:
        recording = await lookup_recording(mbid)
    except Exception as exc:
        logger.warning("MusicBrainz lookup failed for %s: %s", mbid, http.describe_error(exc))
        return []
    credit = _credit(recording.get("artist-credit"))
    isrcs = recording.get("isrcs") or []
    fields = {
        "source": "musicbrainz",
        "confidence": LOOKED_UP_CONFIDENCE,
        "title": recording.get("title"),
        "isrc": isrcs[0] if isrcs else None,
    }
    releases = recording.get("releases") or []
    if not releases:
        return [TrackCandidate(**fields, **_artist_fields(credit), musicbrainz_trackid=mbid)]
    return _release_candidates(
        **fields,
        credit=credit,
        recording_id=mbid,
        releases=releases,
        album_tag=_album_tag(path),
        limit=IDENTIFY_RELEASE_LIMIT,
    )


@dataclass(frozen=True)
class CandidateSources:
    """Which Candidate sources the importer asks, per use. Automatic matching identifies the
    file with `identify`, then takes the best hit of each `match_search` source; the review
    page's search box asks every `manual_search` source."""

    identify: Sequence[CandidateSource]
    match_search: Sequence[CandidateSource]
    manual_search: Sequence[CandidateSource]


def default_candidate_sources() -> CandidateSources:
    itunes, deezer = ItunesSource(), DeezerSource()
    return CandidateSources(
        identify=(AcoustidSource(),),
        match_search=(itunes, deezer),
        manual_search=(itunes, deezer, MusicBrainzSource()),
    )


_active: CandidateSources | None = None


def get_candidate_sources() -> CandidateSources:
    return _active if _active is not None else default_candidate_sources()


def set_candidate_sources(sources: CandidateSources | None) -> None:
    """Replace the sources the importer asks; None restores the real ones."""
    global _active
    _active = sources


# --- A MusicBrainz Candidate's disc total -----------------------------------------------------

# The Candidate sources whose Candidates name a MusicBrainz Release (`musicbrainz_albumid`).
MUSICBRAINZ_SOURCES = ("acoustid+musicbrainz", "musicbrainz")
# Release id -> its number of media, kept for the process: a Release's media don't change, and
# the review page checks where Accept would put a track before Accept itself places it.
_media_counts: dict[str, int] = {}


async def with_disc_total(candidate: dict) -> dict:
    """A MusicBrainz Candidate with its Release's number of media as `disc_total` (TrackTags'),
    looked up once per Release: the recording lookup and search that made the Candidate list
    only the medium the recording is on. Any other Candidate, or a failed lookup (logged), comes
    back as it is, so Accept writes no disc total of its own."""
    release_id = candidate.get("musicbrainz_albumid")
    if (
        candidate.get("source") not in MUSICBRAINZ_SOURCES
        or not release_id
        or candidate.get("disc_total") is not None
    ):
        return candidate
    if release_id not in _media_counts:
        try:
            release = await musicbrainz_api.lookup_release(release_id)
        except Exception as exc:
            logger.warning(
                "MusicBrainz release lookup failed for %s: %s", release_id, http.describe_error(exc)
            )
            return candidate
        media = release.get("media") or []
        if not media:
            return candidate
        _media_counts[release_id] = len(media)
    return {**candidate, "disc_total": _media_counts[release_id]}
