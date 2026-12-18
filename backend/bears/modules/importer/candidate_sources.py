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

import acoustid

from bears.config import settings
from bears.core import http
from bears.core.metadata_apis import acoustid as acoustid_api
from bears.core.metadata_apis import coverartarchive
from bears.core.metadata_apis import deezer as deezer_api
from bears.core.metadata_apis import itunes as itunes_api
from bears.core.metadata_apis import musicbrainz as musicbrainz_api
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
                album_artist=item.get("artistName"),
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
                    album_artist=artist.get("name"),
                    cover_url=(
                        album.get("cover_xl")
                        or album.get("cover_big")
                        or album.get("cover_medium")
                        or album.get("cover")
                    ),
                )
            )
        return candidates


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
            artist_credit = recording.get("artist-credit") or []
            artist = artist_credit[0].get("name") if artist_credit else None
            releases = recording.get("releases") or []
            release_id = releases[0].get("id") if releases else None
            candidates.append(
                TrackCandidate(
                    source="musicbrainz",
                    confidence=float(recording.get("score", 0)) / 100.0,
                    title=recording.get("title"),
                    artist=artist,
                    album=releases[0].get("title") if releases else None,
                    album_artist=artist,
                    musicbrainz_trackid=recording.get("id"),
                    musicbrainz_albumid=release_id,
                    cover_url=coverartarchive.front_cover_url(release_id),
                )
            )
        return candidates


def _fingerprint_file(path: Path) -> tuple[int, str]:
    duration, fingerprint = acoustid.fingerprint_file(str(path))
    if isinstance(fingerprint, bytes):
        fingerprint = fingerprint.decode("ascii")
    return int(duration), fingerprint


class AcoustidSource(CandidateSource):
    """Fingerprints the file, looks it up on AcoustID, then asks MusicBrainz for the release."""

    name = "AcoustID"

    def __init__(
        self,
        lookup_fingerprint: Callable[[str, int], Awaitable[dict]] = acoustid_api.lookup_fingerprint,
        lookup_recording: Callable[[str], Awaitable[dict]] = musicbrainz_api.lookup_recording,
        fingerprint_file: Callable[[Path], tuple[int, str]] = _fingerprint_file,
    ) -> None:
        self._lookup_fingerprint = lookup_fingerprint
        self._lookup_recording = lookup_recording
        self._fingerprint_file = fingerprint_file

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

        artists = recording.get("artists") or []
        artist = artists[0].get("name") if artists else None
        releasegroups = recording.get("releasegroups") or []
        album = releasegroups[0].get("title") if releasegroups else None
        mb_albumid = None

        if mb_trackid:
            await on_step("musicbrainz_lookup")
            # A failed follow-up still leaves a usable Candidate, just without the release.
            try:
                mb_data = await self._lookup_recording(mb_trackid)
                releases = mb_data.get("releases") or []
                if releases:
                    album = album or releases[0].get("title")
                    mb_albumid = releases[0].get("id")
            except Exception as exc:
                logger.warning(
                    "MusicBrainz lookup failed for %s: %s", mb_trackid, http.describe_error(exc)
                )

        return [
            TrackCandidate(
                source="acoustid+musicbrainz",
                confidence=float(best.get("score", 0.0)),
                title=recording.get("title"),
                artist=artist,
                album=album,
                album_artist=artist,
                musicbrainz_trackid=mb_trackid,
                musicbrainz_albumid=mb_albumid,
                cover_url=coverartarchive.front_cover_url(mb_albumid),
            )
        ]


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
