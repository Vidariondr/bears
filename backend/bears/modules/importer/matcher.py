"""The `importer.match` job: identify a newly-arrived file (AcoustID/MusicBrainz), add the best
hit of each text search (iTunes/Deezer), and rank the candidates — every source reached through
`candidate_sources`. A text-search hit that disagrees with the file's complete tags (title and
artist) ranks below them. (Whether a candidate adds to an Existing album is resolved when the row is
served — see `existing_album.py`.) A Candidate source never raises, so a single
flaky/unconfigured API can't fail the whole job — if everything fails, the file's own existing
tags (if any) become a last-resort, low-confidence candidate so the user always has something
to review."""

import json
import logging
import re
import unicodedata
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.db import async_session
from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags
from bears.modules.importer import picked_recording
from bears.modules.importer.candidate_sources import (
    StepCallback,
    get_candidate_sources,
    no_step,
    recording_candidates,
)
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import TrackCandidate
from bears.modules.importer.status import IncomingStatus

logger = logging.getLogger(__name__)

# The job `run_match_job` runs, one per Incoming track (the watcher and Retry enqueue it).
MATCH_JOB = "importer.match"

# The tags-only Candidate's confidence when the file has a title or artist tag.
TAGS_ONLY_CONFIDENCE = 0.1
# Scales a disagreeing text-search hit's confidence (at most 1.0) below TAGS_ONLY_CONFIDENCE,
# keeping the hits' own order among themselves.
DISAGREEING_HIT_FACTOR = TAGS_ONLY_CONFIDENCE * 0.9


def read_existing_tags(path: Path) -> TrackTags:
    """The Incoming track's current tags, or none if they can't be read (WAVE/AIFF, a file
    mutagen doesn't recognize) — matching then relies on fingerprint/filename instead."""
    try:
        return read_tags(path)
    except UnsupportedTagFormatError:
        return TrackTags()


def _tags_only_candidate(existing_tags: TrackTags) -> TrackCandidate:
    has_identifying_tag = bool(existing_tags.title or existing_tags.artist)
    return TrackCandidate(
        source="tags-only",
        confidence=TAGS_ONLY_CONFIDENCE if has_identifying_tag else 0.0,
        **{
            **existing_tags.as_dict(),
            "album_artist": existing_tags.album_artist or existing_tags.artist,
            # Lists only come from a source that names each artist (MusicBrainz); a download's
            # own may contradict its artist tag, so Accept drops them.
            "artists": [],
            "album_artists": [],
        },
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
    return TrackCandidate(
        source="filename", confidence=0.05, title=title, artist=artist, album_artist=artist
    )


_TRAILING_FEATURING = re.compile(r"\s+(?:feat\.|ft\.|feat\s|ft\s).*$", re.IGNORECASE)


# An album's dashed edition suffix: "Doolittle - 2009 Remaster".
_DASHED_SUFFIX = re.compile(r"(?<=\S)\s+[-–—]\s+.*$")


def _normalise(text: str | None, *, artist: bool = False, album: bool = False) -> str:
    """For comparing a search hit with the file's tags: bracketed suffixes ("(Remastered)",
    "[Live]", "(feat. X)") and, on an artist, a trailing " feat. X" dropped, on an album a
    trailing " - …" edition suffix; case, accents, punctuation and repeated whitespace
    ignored."""
    text = _BRACKETED_JUNK.sub(" ", text or "")
    if artist:
        text = _TRAILING_FEATURING.sub("", text)
    if album:
        text = _DASHED_SUFFIX.sub("", text.strip())
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^\w\s]|_", "", text.casefold())
    return " ".join(text.split())


def _agrees_with_tags(hit: TrackCandidate, tags: TrackTags) -> bool:
    same_title = _normalise(hit.title) == _normalise(tags.title)
    return same_title and _normalise(hit.artist, artist=True) == _normalise(
        tags.artist, artist=True
    )


def _demote_if_disagreeing(hit: TrackCandidate, tags: TrackTags) -> TrackCandidate:
    """A text-search hit only matched the query's words, so one whose title or artist disagrees
    with the file's complete tags is probably a different song: it drops below the tags-only
    Candidate (kept, not dropped, in case the tags are the ones that are wrong)."""
    if _agrees_with_tags(hit, tags):
        return hit
    return hit.model_copy(update={"confidence": hit.confidence * DISAGREEING_HIT_FACTOR})


_BLANK_KEY = ("", "", "", "", None, None, None)


def _dedupe_key(candidate: TrackCandidate) -> tuple:
    """Two Candidates are duplicates when they'd write the same tags; one Release per Candidate
    means the same song and album title in different years or track numbers are not."""
    return (
        (candidate.title or "").strip().lower(),
        (candidate.artist or "").strip().lower(),
        (candidate.album or "").strip().lower(),
        (candidate.album_artist or "").strip().lower(),
        candidate.year,
        candidate.disc,
        candidate.track,
    )


def dedupe_merge(existing: list[TrackCandidate], new: list[TrackCandidate]) -> list[TrackCandidate]:
    # Manual search results are appended in order, after `existing`: the page names Candidates
    # by id, so order doesn't affect the selection, but appending keeps the list the user was
    # looking at where it was.
    seen = {_dedupe_key(c) for c in existing}
    merged = list(existing)
    for candidate in new:
        key = _dedupe_key(candidate)
        if key != _BLANK_KEY and key in seen:
            continue
        seen.add(key)
        merged.append(candidate)
    return merged


async def gather_candidates(path: Path, on_step: StepCallback = no_step) -> list[TrackCandidate]:
    existing_tags = read_existing_tags(path)
    sources = get_candidate_sources()

    candidates: list[TrackCandidate] = []
    for source in sources.identify:
        candidates.extend(await source.identify(path, on_step))
    identified = max(candidates, key=lambda c: c.confidence, default=None)

    # Tags empty and identifying gave nothing — the filename is the only signal left, so fold it
    # into the search query as a last resort rather than leaving text search with nothing.
    tags_unreliable = not existing_tags.artist and not existing_tags.title
    filename_artist, filename_title = (
        _parse_filename(path) if tags_unreliable and identified is None else (None, None)
    )

    query = " ".join(
        p
        for p in (
            existing_tags.artist or (identified.artist if identified else None) or filename_artist,
            existing_tags.title or (identified.title if identified else None) or filename_title,
        )
        if p
    )

    search_hits: list[TrackCandidate] = []
    if query:
        for source in sources.match_search:
            search_hits.extend(await source.search(query, 1, on_step))
    if existing_tags.title and existing_tags.artist:
        search_hits = [_demote_if_disagreeing(hit, existing_tags) for hit in search_hits]
    candidates.extend(search_hits)

    if tags_unreliable and identified is None and not search_hits:
        filename_candidate = _filename_candidate(filename_artist, filename_title)
        if filename_candidate is not None:
            candidates.append(filename_candidate)

    candidates.append(_tags_only_candidate(existing_tags))

    deduped: list[TrackCandidate] = []
    seen: set[tuple] = set()
    for candidate in sorted(candidates, key=lambda c: c.confidence, reverse=True):
        key = _dedupe_key(candidate)
        if key != _BLANK_KEY and key in seen:
            continue
        seen.add(key)
        deduped.append(candidate)

    return deduped


async def _with_picked_recording(
    session: AsyncSession, pending: PendingImport, candidates: list[TrackCandidate], path: Path
) -> list[TrackCandidate]:
    """A file downloaded for a Discovery request gets a Candidate for the recording the user
    picked, looked up when no source proposed it (served first: `picked_recording.picked_first`)."""
    picked = await picked_recording.picked_recording(session, pending)
    if picked is None or any(c.musicbrainz_trackid == picked for c in candidates):
        return candidates
    return dedupe_merge(candidates, await recording_candidates(picked, path))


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
            candidates = await _with_picked_recording(session, pending, candidates, source_path)
            pending.candidates_json = json.dumps([c.model_dump() for c in candidates])
            pending.status = IncomingStatus.NEEDS_REVIEW
        except Exception as exc:
            logger.exception("matching failed for %s", source_path)
            pending.status = IncomingStatus.ERROR
            pending.error = str(exc)
        pending.matching_step = None
        await session.commit()
