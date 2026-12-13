"""The `importer.match` job: fingerprint a newly-arrived file, look it up against AcoustID/
MusicBrainz, supplement with iTunes/Deezer text search, rank the candidates, and check whether
each candidate's album already exists in the library. Every external lookup is wrapped so a
single flaky/unconfigured API can't fail the whole job — if everything fails, the file's own
existing tags (if any) become a last-resort, low-confidence candidate so the user always has
something to review."""

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

import acoustid
import mutagen

from bears.config import settings
from bears.core.db import async_session
from bears.core.library_layout import sanitize_component
from bears.core.metadata_apis import acoustid as acoustid_api
from bears.core.metadata_apis import deezer as deezer_api
from bears.core.metadata_apis import itunes as itunes_api
from bears.core.metadata_apis import musicbrainz as musicbrainz_api
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import TrackCandidate

logger = logging.getLogger(__name__)

# Reports the matching step about to run (see PendingImportOut.matching_step). Only steps that
# actually run are reported, so a skipped one (e.g. AcoustID unconfigured) never shows up.
StepCallback = Callable[[str], Awaitable[None]]


async def _no_step(_step: str) -> None:
    return None


AUDIO_EXTENSIONS = {".mp3", ".flac", ".m4a", ".ogg", ".oga", ".opus", ".wav", ".aiff", ".aif"}


def read_existing_tags(path: Path) -> dict[str, str]:
    try:
        audio = mutagen.File(path, easy=True)
    except Exception:
        return {}
    if audio is None:
        return {}
    tags: dict[str, str] = {}
    for key in ("title", "artist", "album", "albumartist", "tracknumber", "discnumber", "date"):
        values = audio.get(key)
        if values:
            tags[key] = str(values[0])
    return tags


def _parse_leading_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value.split("/")[0])
    except ValueError:
        return None


def _parse_year(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value[:4])
    except ValueError:
        return None


def _fingerprint_file(path: Path) -> tuple[int, str] | None:
    try:
        duration, fingerprint = acoustid.fingerprint_file(str(path))
    except Exception as exc:
        logger.warning("fingerprinting failed for %s: %s", path, exc)
        return None
    if isinstance(fingerprint, bytes):
        fingerprint = fingerprint.decode("ascii")
    return int(duration), fingerprint


async def _acoustid_candidate(path: Path, on_step: StepCallback = _no_step) -> TrackCandidate | None:
    if not settings.acoustid_api_key:
        logger.debug("AcoustID not configured, skipping fingerprint match for %s", path)
        return None

    await on_step("fingerprinting")
    fingerprinted = await asyncio.to_thread(_fingerprint_file, path)
    if fingerprinted is None:
        return None
    duration, fingerprint = fingerprinted

    await on_step("acoustid_lookup")
    try:
        response = await acoustid_api.lookup_fingerprint(fingerprint, duration)
    except Exception as exc:
        logger.warning("AcoustID lookup failed: %s", exc)
        return None

    results = response.get("results") or []
    if not results:
        return None
    best = max(results, key=lambda r: r.get("score", 0))
    recordings = best.get("recordings") or []
    if not recordings:
        return None
    recording = recordings[0]
    mb_trackid = recording.get("id")

    title = recording.get("title")
    artists = recording.get("artists") or []
    artist = artists[0].get("name") if artists else None
    album = None
    mb_albumid = None
    releasegroups = recording.get("releasegroups") or []
    if releasegroups:
        album = releasegroups[0].get("title")

    if mb_trackid:
        await on_step("musicbrainz_lookup")
        try:
            mb_data = await musicbrainz_api.lookup_recording(mb_trackid)
            releases = mb_data.get("releases") or []
            if releases:
                album = album or releases[0].get("title")
                mb_albumid = releases[0].get("id")
        except Exception as exc:
            logger.warning("MusicBrainz lookup failed for %s: %s", mb_trackid, exc)

    return TrackCandidate(
        source="acoustid+musicbrainz",
        confidence=float(best.get("score", 0.0)),
        title=title,
        artist=artist,
        album=album,
        album_artist=artist,
        musicbrainz_trackid=mb_trackid,
        musicbrainz_albumid=mb_albumid,
    )


def _itunes_result_to_candidate(item: dict, confidence: float) -> TrackCandidate:
    return TrackCandidate(
        source="itunes",
        confidence=confidence,
        title=item.get("trackName"),
        artist=item.get("artistName"),
        album=item.get("collectionName"),
        album_artist=item.get("artistName"),
        track=item.get("trackNumber"),
        disc=item.get("discNumber"),
        year=_parse_year(item.get("releaseDate")),
        cover_url=item.get("artworkUrl100"),
    )


def _deezer_result_to_candidate(item: dict, confidence: float) -> TrackCandidate:
    album = item.get("album") or {}
    artist = item.get("artist") or {}
    return TrackCandidate(
        source="deezer",
        confidence=confidence,
        title=item.get("title"),
        artist=artist.get("name"),
        album=album.get("title"),
        album_artist=artist.get("name"),
        cover_url=album.get("cover_medium") or album.get("cover"),
    )


def _musicbrainz_result_to_candidate(recording: dict) -> TrackCandidate:
    artist_credit = recording.get("artist-credit") or []
    artist = artist_credit[0].get("name") if artist_credit else None
    releases = recording.get("releases") or []
    album = releases[0].get("title") if releases else None
    mb_albumid = releases[0].get("id") if releases else None
    return TrackCandidate(
        source="musicbrainz",
        confidence=float(recording.get("score", 0)) / 100.0,
        title=recording.get("title"),
        artist=artist,
        album=album,
        album_artist=artist,
        musicbrainz_trackid=recording.get("id"),
        musicbrainz_albumid=mb_albumid,
    )


async def _itunes_candidate(query: str) -> TrackCandidate | None:
    try:
        response = await itunes_api.search(query)
    except Exception as exc:
        logger.warning("iTunes search failed: %s", exc)
        return None
    results = response.get("results") or []
    if not results:
        return None
    return _itunes_result_to_candidate(results[0], confidence=0.5)


async def _deezer_candidate(query: str) -> TrackCandidate | None:
    try:
        response = await deezer_api.search_track(query)
    except Exception as exc:
        logger.warning("Deezer search failed: %s", exc)
        return None
    results = response.get("data") or []
    if not results:
        return None
    return _deezer_result_to_candidate(results[0], confidence=0.5)


async def search_itunes_candidates(query: str, limit: int = 10) -> list[TrackCandidate]:
    try:
        response = await itunes_api.search(query)
    except Exception as exc:
        logger.warning("iTunes search failed: %s", exc)
        return []
    results = (response.get("results") or [])[:limit]
    return [
        _itunes_result_to_candidate(item, confidence=0.5 - 0.01 * rank)
        for rank, item in enumerate(results)
    ]


async def search_deezer_candidates(query: str, limit: int = 10) -> list[TrackCandidate]:
    try:
        response = await deezer_api.search_track(query)
    except Exception as exc:
        logger.warning("Deezer search failed: %s", exc)
        return []
    results = (response.get("data") or [])[:limit]
    return [
        _deezer_result_to_candidate(item, confidence=0.5 - 0.01 * rank)
        for rank, item in enumerate(results)
    ]


async def search_musicbrainz_candidates(query: str, limit: int = 10) -> list[TrackCandidate]:
    try:
        response = await musicbrainz_api.search_recordings(query, limit)
    except Exception as exc:
        logger.warning("MusicBrainz search failed: %s", exc)
        return []
    recordings = (response.get("recordings") or [])[:limit]
    return [_musicbrainz_result_to_candidate(recording) for recording in recordings]


def _tags_only_candidate(existing_tags: dict[str, str]) -> TrackCandidate:
    has_identifying_tag = bool(existing_tags.get("title") or existing_tags.get("artist"))
    return TrackCandidate(
        source="tags-only",
        confidence=0.1 if has_identifying_tag else 0.0,
        title=existing_tags.get("title"),
        artist=existing_tags.get("artist"),
        album=existing_tags.get("album"),
        album_artist=existing_tags.get("albumartist") or existing_tags.get("artist"),
        track=_parse_leading_int(existing_tags.get("tracknumber")),
        disc=_parse_leading_int(existing_tags.get("discnumber")),
        year=_parse_year(existing_tags.get("date")),
    )


# Common junk in YouTube-rip filenames, e.g. "(Official Video)", "[Lyrics]" — stripped rather
# than keyword-matched since wording varies endlessly but the bracket pattern doesn't. Each
# alternative pairs its own bracket type so mixed groups like "(Live [2020])" don't leave a
# stray closing bracket behind.
_BRACKETED_JUNK = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")


def _parse_filename(path: Path) -> tuple[str | None, str | None]:
    stem = _BRACKETED_JUNK.sub(" ", path.stem.replace("_", " "))
    stem = " ".join(stem.split())
    if not stem:
        return None, None
    parts = re.split(r"\s+-\s+", stem, maxsplit=1)
    if len(parts) == 2 and parts[0] and parts[1]:
        return parts[0].strip(), parts[1].strip()
    return None, stem


def _filename_candidate(artist: str | None, title: str | None) -> TrackCandidate | None:
    if not title:
        return None
    return TrackCandidate(source="filename", confidence=0.05, title=title, artist=artist, album_artist=artist)


def _dedupe_key(candidate: TrackCandidate) -> tuple[str, str, str]:
    return (
        (candidate.title or "").strip().lower(),
        (candidate.artist or "").strip().lower(),
        (candidate.album or "").strip().lower(),
    )


def dedupe_merge(existing: list[TrackCandidate], new: list[TrackCandidate]) -> list[TrackCandidate]:
    # Manual search results are appended, never used to re-sort `existing` — callers may already
    # hold a candidate_index into that list (selected in the UI, or mid-flight in an accept
    # request), and resorting here would silently repoint it at a different candidate.
    seen = {_dedupe_key(c) for c in existing}
    merged = list(existing)
    for candidate in new:
        key = _dedupe_key(candidate)
        if key != ("", "", "") and key in seen:
            continue
        seen.add(key)
        merged.append(candidate)
    return merged


def check_album_fit(
    library_dir: Path, album_artist: str | None, album: str | None
) -> tuple[bool, int | None]:
    if not album_artist or not album:
        return False, None
    album_dir = library_dir / sanitize_component(album_artist) / sanitize_component(album)
    if not album_dir.is_dir():
        return False, None
    track_count = sum(1 for f in album_dir.iterdir() if f.suffix.lower() in AUDIO_EXTENSIONS)
    return True, track_count


async def gather_candidates(path: Path, on_step: StepCallback = _no_step) -> list[TrackCandidate]:
    existing_tags = read_existing_tags(path)

    candidates: list[TrackCandidate] = []

    acoustid_candidate = await _acoustid_candidate(path, on_step)
    if acoustid_candidate is not None:
        candidates.append(acoustid_candidate)

    # Tags empty and AcoustID gave nothing — the filename is the only signal left, so fold it
    # into the search query as a last resort rather than leaving iTunes/Deezer with nothing.
    tags_unreliable = not existing_tags.get("artist") and not existing_tags.get("title")
    filename_artist, filename_title = (
        _parse_filename(path) if tags_unreliable and acoustid_candidate is None else (None, None)
    )

    query = " ".join(
        p
        for p in (
            existing_tags.get("artist")
            or (acoustid_candidate.artist if acoustid_candidate else None)
            or filename_artist,
            existing_tags.get("title")
            or (acoustid_candidate.title if acoustid_candidate else None)
            or filename_title,
        )
        if p
    )

    itunes_candidate: TrackCandidate | None = None
    deezer_candidate: TrackCandidate | None = None
    if query:
        await on_step("itunes_search")
        itunes_candidate = await _itunes_candidate(query)
        if itunes_candidate is not None:
            candidates.append(itunes_candidate)

        await on_step("deezer_search")
        deezer_candidate = await _deezer_candidate(query)
        if deezer_candidate is not None:
            candidates.append(deezer_candidate)

    if tags_unreliable and acoustid_candidate is None and itunes_candidate is None and deezer_candidate is None:
        filename_candidate = _filename_candidate(filename_artist, filename_title)
        if filename_candidate is not None:
            candidates.append(filename_candidate)

    candidates.append(_tags_only_candidate(existing_tags))

    deduped: list[TrackCandidate] = []
    seen: set[tuple[str, str, str]] = set()
    for candidate in sorted(candidates, key=lambda c: c.confidence, reverse=True):
        key = _dedupe_key(candidate)
        if key != ("", "", "") and key in seen:
            continue
        seen.add(key)
        deduped.append(candidate)

    for candidate in deduped:
        fits, track_count = check_album_fit(settings.library_dir, candidate.album_artist, candidate.album)
        candidate.fits_existing_album = fits
        candidate.existing_album_track_count = track_count

    return deduped


async def run_match_job(payload: dict) -> None:
    pending_import_id = payload["pending_import_id"]
    source_path = Path(payload["source_path"])

    async with async_session() as session:
        pending = await session.get(PendingImport, pending_import_id)
        if pending is None:
            return

        async def record_step(step: str) -> None:
            # Commit each step so the review page (a different session) sees it mid-match.
            pending.matching_step = step
            await session.commit()

        try:
            candidates = await gather_candidates(source_path, record_step)
            pending.candidates_json = json.dumps([c.model_dump() for c in candidates])
            pending.status = "needs_review"
        except Exception as exc:  # noqa: BLE001 - a match failure must not crash the worker
            logger.exception("matching failed for %s", source_path)
            pending.status = "error"
            pending.error = str(exc)
        pending.matching_step = None
        await session.commit()
