"""Library Candidates (GLOSSARY.md): the Library as a Candidate source. When an Incoming track's
recording is on a linked Library album's Release, it is offered "Into *Discovery* (your Library)",
with tags that make it join that album: album-level fields from the album's own files, its
position from the cached tracklist, recording-level fields from the Candidate that matched (or the
file's own tags).

Computed each time a row is served (never stored), from cached tracklists only, so a Library scan,
a new link or another Accept shows up at once. Their ids are derived from album + release track,
so a pick survives the next serve.

Also offered by album name (`album_name_candidates`): for a Library album by the same album artist
whose name is the track's album without an edition suffix, or the same name on another Release.
Those take their position from the Candidate, and their ids derive from album + Candidate."""

import asyncio
import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import (
    AlbumInLibrary,
    Fit,
    LibraryTrack,
    Recording,
    album_artist_name,
    albums_by_album_artist,
    fits,
)
from bears.core.tags import TrackTags, UnsupportedTagFormatError, open_audio, tags_of
from bears.modules.importer.existing_album import album_key_of
from bears.modules.importer.matcher import _BRACKETED_JUNK, _DASHED_SUFFIX, _normalise
from bears.modules.importer.schemas import LibraryFit, TrackCandidate

SOURCE = "library"
CONFIDENCE = 1.0
PROBABLE_CONFIDENCE = 0.5  # only the title and length matched
JOINS_CONFIDENCE = 0.4  # only the album artist and album name matched
# Candidates that only read back the file itself: if none is there, the file's tags are asked.
_FILE_SOURCES = {"tags-only"}


def _read(path: Path) -> tuple[TrackTags, float | None]:
    try:
        audio = open_audio(path)
    except UnsupportedTagFormatError:
        return TrackTags(), None
    return tags_of(audio), getattr(getattr(audio, "info", None), "length", None)


def _most_common(values: Iterable[Any]) -> Any:
    counts = Counter(v for v in values if v not in (None, ""))
    return counts.most_common(1)[0][0] if counts else None


def _artist_tags(track: LibraryTrack) -> TrackTags:
    def listed(value: str | None) -> tuple[str, ...] | None:
        return tuple(json.loads(value)) if value else None

    return TrackTags(
        album_artist=track.album_artist,
        album_artists=listed(track.album_artists),
        artist=track.artist,
        artists=listed(track.artists),
    )


def _album_fields(tracks: list[LibraryTrack]) -> dict[str, Any]:
    """The album-level tags the album's own files carry (the most common value of each), so the
    new file gets the same album key. Files without an album artist are grouped by the album
    artist Navidrome gives them (`album_artist_name`: their first artist, say), so that stands
    in for it."""
    album_artists = _most_common(t.album_artists for t in tracks)
    return {
        "album": _most_common(t.album for t in tracks),
        "album_artist": _most_common(t.album_artist for t in tracks)
        or _most_common(album_artist_name(_artist_tags(t)) for t in tracks),
        "album_artists": json.loads(album_artists) if album_artists else [],
        "year": _most_common(t.year for t in tracks),
        "musicbrainz_albumid": _most_common(t.musicbrainz_albumid for t in tracks),
    }


def _candidate_id(fit: Fit) -> str:
    track = fit.release_track
    seed = f"{fit.album.key}\n{track.disc}\n{track.position}"
    return f"{SOURCE}-{hashlib.sha1(seed.encode()).hexdigest()[:16]}"


def _type_rank(release_type: str | None) -> int:
    kind = (release_type or "").casefold()
    if kind == "album":
        return 0
    if kind in ("compilation", "compile"):
        return 2
    return 1


def _sort_key(candidate_fit: tuple[TrackCandidate, Fit]) -> tuple:
    """Missing-track fills first, then plain Album before compilation, then earliest date."""
    _, fit = candidate_fit
    date = fit.tracklist.date
    return (fit.present is not None, _type_rank(fit.tracklist.type), date is None, date or "")


def _library_candidate(fit: Fit, recording: dict[str, Any]) -> TrackCandidate:
    track = fit.release_track
    fields = _album_fields(fit.album.tracks)
    release_type = fit.tracklist.type
    return TrackCandidate(
        id=_candidate_id(fit),
        source=SOURCE,
        confidence=PROBABLE_CONFIDENCE if fit.probable else CONFIDENCE,
        **fields,
        title=recording.get("title"),
        artist=recording.get("artist"),
        artists=recording.get("artists") or [],
        musicbrainz_trackid=recording.get("musicbrainz_trackid"),
        isrc=recording.get("isrc"),
        disc=track.disc,
        track=track.position,
        # Deezer's track ids aren't MusicBrainz release track ids.
        musicbrainz_releasetrackid=(
            track.release_track_id if fit.link.source == "musicbrainz" else None
        ),
        release_type=None if _type_rank(release_type) == 0 else release_type,
        library_fit=LibraryFit(
            kind="fills" if fit.present is None else "duplicate",
            probable=fit.probable,
            album=fields["album"],
            disc=track.disc,
            track=track.position,
            discs=len({t.disc for t in fit.tracklist.tracks}),
            present_track_id=fit.present.id if fit.present is not None else None,
        ),
    )


async def library_candidates(
    session: AsyncSession, candidates: list[TrackCandidate], source_path: Path
) -> list[TrackCandidate]:
    """One Library Candidate per linked album the Incoming track fits, in the order they go on
    top of the list. Each of `candidates` is tried (a tags-only one is the file's own tags; with
    none, the file's tags are tried too)."""
    file_tags, length = await asyncio.to_thread(_read, source_path)
    recordings: list[dict[str, Any]] = [c.model_dump() for c in candidates]
    if not any(c.source in _FILE_SOURCES for c in candidates):
        recordings.append({**file_tags.as_dict(), "artists": []})
    found = await fits(
        session,
        [
            Recording(
                title=r.get("title"),
                length=length,
                recording_id=r.get("musicbrainz_trackid"),
                isrc=r.get("isrc") or file_tags.isrc,
                album_key=album_key_of(TrackTags.from_mapping(r)),
            )
            for r in recordings
        ],
    )
    made = [(_library_candidate(fit, recordings[fit.recording]), fit) for fit in found]
    return [candidate for candidate, _ in sorted(made, key=_sort_key)]


_NUMBER = re.compile(r"\d+")


def _album_name(text: str | None) -> tuple[str, list[int]]:
    """The album name as compared: without its edition suffixes, plus the numbers in what was
    dropped other than a 4-digit year ("Vol. 2", "(Part 1)", "(Disc 2)" name another album, not
    an edition of it), so two names agree only when those numbers do too."""
    text = text or ""
    dropped = _BRACKETED_JUNK.findall(text)
    dashed = _DASHED_SUFFIX.search(_BRACKETED_JUNK.sub(" ", text).strip())
    if dashed is not None:
        dropped.append(dashed.group())
    numbers = [int(n) for n in _NUMBER.findall(" ".join(dropped)) if len(n) != 4]
    return _normalise(text, album=True), sorted(numbers)


def _joining_candidate(
    album: AlbumInLibrary, recording: dict[str, Any], seed: str
) -> TrackCandidate:
    fields = _album_fields(album.tracks)
    seed = f"{album.key}\n{seed}"
    return TrackCandidate(
        id=f"{SOURCE}-{hashlib.sha1(seed.encode()).hexdigest()[:16]}",
        source=SOURCE,
        confidence=JOINS_CONFIDENCE,
        **fields,
        title=recording.get("title"),
        artist=recording.get("artist"),
        artists=recording.get("artists") or [],
        musicbrainz_trackid=recording.get("musicbrainz_trackid"),
        isrc=recording.get("isrc"),
        disc=recording.get("disc"),
        track=recording.get("track"),
        library_fit=LibraryFit(
            kind="joins",
            probable=False,
            album=fields["album"],
            track_album=recording.get("album"),
        ),
    )


async def album_name_candidates(
    session: AsyncSession,
    candidates: list[TrackCandidate],
    source_path: Path,
    offered: list[TrackCandidate],
) -> list[TrackCandidate]:
    """One Library Candidate per Library album the Incoming track names without joining it: the
    same album artist (as the album key compares it) and the same album name once edition
    suffixes ("(Remastered)", " - 2009 Remaster") are dropped and case, accents and punctuation
    ignored, but another album key (another edition, or a Release id the album lacks). Tried
    for each of `candidates` in order (and the file's own tags, as `library_candidates` does);
    left out for an album one of them (or the file's own tags) already joins, or one of
    `offered` is for."""
    recordings: list[tuple[str, dict[str, Any]]] = [(c.id, c.model_dump()) for c in candidates]
    taken = {album_key_of(c) for c in [*candidates, *offered]}
    if not any(c.source in _FILE_SOURCES for c in candidates):
        file_tags = (await asyncio.to_thread(_read, source_path))[0]
        recordings.append(("file", {**file_tags.as_dict(), "artists": []}))
        taken.add(album_key_of(file_tags))
    named = [
        (seed, r, album_artist_name(TrackTags.from_mapping(r)), _album_name(r.get("album")))
        for seed, r in recordings
    ]
    by_artist = await albums_by_album_artist(session, [artist for _, _, artist, _ in named])
    made: dict[str, TrackCandidate] = {}
    for seed, recording, artist, name in named:
        if not (artist and name[0]):
            continue
        for album in by_artist.get(artist, []):
            if album.key in taken or album.key in made or _album_name(album.album) != name:
                continue
            made[album.key] = _joining_candidate(album, recording, seed)
    return list(made.values())
