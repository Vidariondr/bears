"""Requested files (Library ticket 31): an Incoming track whose file answers a Download request
(`bears.core.library.download_requests`) gets what was asked for on top of its Candidates.

- A Redownload gets a **Replacement Candidate** "Replaces *Doolittle* track 1 (your Library)": the
  Library track's own tags; Accept swaps the new audio in under them (`accept_replacement`).
- A Missing track gets a **pinned Library Candidate** "Fills track 3 of *Discovery*
  (requested)", built like any Library Candidate, even when ordinary fit wouldn't find it.

(A Discovery request names no target; its picked recording is served first instead:
`picked_recording.py`.)

Computed each time the row is served, so a request cancelled since it arrived (its track removed,
its Missing track filled another way) leaves an ordinary Incoming track. Accept or Reject closes
the request (`close`)."""

import asyncio
import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.covers import copy_pictures
from bears.core.library import Fit, LibraryTrack, albums_by_key, cached_tracklist, release_link
from bears.core.library.download_requests import (
    arrived_request,
    close_request,
    missing_tracks,
)
from bears.core.library.matching import LENGTH_TOLERANCE
from bears.core.library_edits import replace_track_audio, track_for_editing
from bears.core.tags import (
    UnsupportedTagFormatError,
    copy_kept_tags,
    open_audio,
    remove_leftover_tags,
)
from bears.modules.importer.library_candidates import _library_candidate
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import AudioFacts, Replacement, TrackCandidate

logger = logging.getLogger(__name__)

SOURCE = "replacement"
REDOWNLOAD_LABEL = "Redownload"


def _facts(path: Path) -> AudioFacts:
    """The file's format, bitrate and length (unknown ones None)."""
    try:
        info = getattr(open_audio(path, easy=False), "info", None)
    except UnsupportedTagFormatError:
        info = None
    bitrate = getattr(info, "bitrate", None)
    return AudioFacts(
        format=path.suffix.lstrip(".").lower(),
        bitrate=bitrate or None,
        length=getattr(info, "length", None),
    )


def _differs(a: float | None, b: float | None) -> bool:
    return a is not None and b is not None and abs(a - b) > LENGTH_TOLERANCE


async def _replacement(session: AsyncSession, request_id: int, track_id: int, source: Path):
    track = await session.get(LibraryTrack, track_id)
    if track is None:
        return None
    new = await asyncio.to_thread(_facts, source)
    editing = await track_for_editing(track_id)
    return TrackCandidate(
        id=f"{SOURCE}-{request_id}",
        source=SOURCE,
        confidence=1.0,
        title=track.title,
        artist=track.artist,
        album=track.album,
        album_artist=track.album_artist,
        track=track.track,
        disc=track.disc,
        year=track.year,
        musicbrainz_trackid=track.musicbrainz_trackid,
        musicbrainz_releasetrackid=track.musicbrainz_releasetrackid,
        musicbrainz_albumid=track.musicbrainz_albumid,
        replacement=Replacement(
            track_id=track.id,
            album=track.album,
            disc=track.disc,
            track=track.track,
            old=AudioFacts(format=track.format, bitrate=track.bitrate, length=track.length),
            new=new,
            length_differs=_differs(track.length, new.length),
            waiting=editing.reason if editing is not None and not editing.editable else None,
        ),
    )


async def _pinned(
    session: AsyncSession, album_key: str, release_track_id: str, source: Path
) -> TrackCandidate | None:
    missing = {t.release_track_id: t for t in await missing_tracks(session, album_key)}
    release_track = missing.get(release_track_id)
    album = (await albums_by_key(session, [album_key])).get(album_key)
    tracklist = await cached_tracklist(session, album_key)
    link = await release_link(session, album_key)
    if release_track is None or album is None or tracklist is None or link is None:
        return None
    fit = Fit(album, link, tracklist, release_track, "recording_id", 0, None)
    candidate = _library_candidate(
        fit,
        {
            "title": release_track.title,
            "artist": release_track.artist or album.tracks[0].album_artist,
            "musicbrainz_trackid": release_track.recording_id,
            "isrc": release_track.isrc,
        },
    )
    length = (await asyncio.to_thread(_facts, source)).length
    assert candidate.library_fit is not None
    candidate.library_fit.requested = True
    candidate.library_fit.length_differs = _differs(release_track.length, length)
    return candidate


async def requested_candidate(
    session: AsyncSession, pending: PendingImport
) -> TrackCandidate | None:
    """The Candidate the Incoming track's Download request asks for, while the request is open
    and its target still there; None otherwise."""
    if pending.download_request_id is None:
        return None
    request = await arrived_request(session, pending.download_request_id)
    if request is None:
        return None
    source = Path(pending.source_path)
    if request.track_id is not None:
        return await _replacement(session, request.id, request.track_id, source)
    if request.album_key is not None and request.release_track_id is not None:
        return await _pinned(session, request.album_key, request.release_track_id, source)
    return None


async def is_requested(session: AsyncSession, pending: PendingImport) -> bool:
    """Whether the Incoming track's open Download request already says where it goes (a
    Redownload or a Missing track; a Discovery request names no target). Such a file is never
    put in an Incoming album."""
    if pending.download_request_id is None:
        return False
    request = await arrived_request(session, pending.download_request_id)
    return request is not None and (
        request.track_id is not None
        or (request.album_key is not None and request.release_track_id is not None)
    )


async def close(pending: PendingImport) -> None:
    """Accept or Reject ends the Incoming track's Download request, if it has one."""
    if pending.download_request_id is not None:
        await close_request(pending.download_request_id)


async def replacement_path(
    session: AsyncSession, candidate: TrackCandidate, source: Path
) -> Path | None:
    """Where Accept puts a Replacement Candidate's file: the Library track's path, with the new
    file's extension (MP3 → FLAC). None when the track is gone."""
    assert candidate.replacement is not None
    track = await session.get(LibraryTrack, candidate.replacement.track_id)
    return Path(track.path).with_suffix(source.suffix) if track is not None else None


class ReplacementWaiting(Exception):
    """Accept of a Replacement Candidate while its Library track has a Pending move. The
    message is for the user."""


def _prepare(source: Path, library_file: Path) -> None:
    """The download's own tags go (Leftover tags), and it takes the Library file's genre,
    composer, lyrics and embedded pictures; the engine then writes the track's tags exactly."""
    remove_leftover_tags(source)
    copy_kept_tags(library_file, source)
    copy_pictures(library_file, source)


async def accept_replacement(
    candidate: TrackCandidate, source: Path, replaygain
) -> tuple[Path, str | None]:
    """Swap the Incoming file in for the Library track's audio as an undoable Library edit (the
    old file set aside, the track's tags as they are now written onto the new one). `replaygain`
    measures and writes the new file's ReplayGain, returning a warning or None. Returns where the
    file now is and that warning. Raises ReplacementWaiting, EditRefused or EditFailed."""
    assert candidate.replacement is not None
    track_id = candidate.replacement.track_id
    editing = await track_for_editing(track_id)
    if editing is None:
        raise ReplacementWaiting("The Library track this replaces is gone.")
    if not editing.editable:
        raise ReplacementWaiting(f"{editing.reason}.")
    await asyncio.to_thread(_prepare, source, editing.path)
    warning = await replaygain(source)
    result = await replace_track_audio(track_id, source, label=REDOWNLOAD_LABEL)
    return result.files[0].path, warning
