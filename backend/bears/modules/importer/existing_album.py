"""Existing album resolution: where in the library a Candidate's album folder would be, according
to the configured layout template, and whether it already exists.

The album folder is the directory part of the path `accept` would render for that Candidate, so
detection follows the template (and its sanitization) exactly instead of assuming
`album_artist/album`. It is computed when a row is served rather than at match time, so it stays
correct after the template changes or other tracks are accepted into the album.
"""

import re
from pathlib import Path
from typing import Any

from bears.core.covers import find_folder_cover
from bears.core.library_layout import UnusableLayoutError, render_library_path
from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags
from bears.modules.importer.matcher import AUDIO_EXTENSIONS
from bears.modules.importer.schemas import ExistingAlbumTrack, TrackCandidate

_LEADING_NUMBER = re.compile(r"^\s*(\d+)")


def layout_tags(tags: dict[str, Any], source_path: Path) -> dict[str, Any]:
    """The tag dict handed to the layout template, shared by accept and Existing album detection
    so both always agree on where a track goes."""
    return {
        "album_artist": tags.get("album_artist") or "Unknown Artist",
        "artist": tags.get("artist") or tags.get("album_artist") or "Unknown Artist",
        "album": tags.get("album") or "Unknown Album",
        "track": tags.get("track") or 0,
        "disc": tags.get("disc") or 1,
        "year": tags.get("year") or 0,
        "title": tags.get("title") or source_path.stem,
        "ext": source_path.suffix.lstrip(".").lower(),
    }


def existing_album_dir(
    library_dir: Path, template: str, candidate: TrackCandidate, source_path: Path
) -> Path | None:
    """The Candidate's album folder if it already exists in the library, else None. Candidates
    without an album artist and album never match, so "Unknown Artist/Unknown Album" isn't
    reported as an Existing album."""
    if not candidate.album_artist or not candidate.album:
        return None
    try:
        target = render_library_path(
            library_dir, template, layout_tags(candidate.model_dump(), source_path)
        )
    except UnusableLayoutError:
        # A template referencing an unknown field, or rendering outside the library, has no
        # meaningful album folder; accept will surface the real error.
        return None
    album_dir = target.parent
    if album_dir == library_dir.resolve() or not album_dir.is_dir():
        return None
    return album_dir


def album_tracks(album_dir: Path) -> list[ExistingAlbumTrack]:
    """The audio tracks already in an album folder, ordered by disc, track number, then filename.
    Track number and title come from each file's tags; a file whose tags are missing or
    unreadable falls back to its filename (title = stem, track = its leading number)."""
    tracks = []
    for path in album_dir.iterdir():
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXTENSIONS:
            continue
        try:
            tags = read_tags(path)
        except UnsupportedTagFormatError:
            tags = TrackTags()
        leading = _LEADING_NUMBER.match(path.stem)
        tracks.append(
            ExistingAlbumTrack(
                disc=tags.disc,
                track=tags.track
                if tags.track is not None
                else (int(leading.group(1)) if leading else None),
                title=tags.title or path.stem,
                filename=path.name,
            )
        )
    tracks.sort(key=lambda t: (t.disc or 1, t.track is None, t.track or 0, t.filename))
    return tracks


def annotate_existing_album(
    candidates: list[TrackCandidate], library_dir: Path, template: str, source_path: Path
) -> None:
    """Set each Candidate's Existing album fields (and its album's Folder cover) in place. Never
    reorders the list."""
    for candidate in candidates:
        album_dir = existing_album_dir(library_dir, template, candidate, source_path)
        tracks = album_tracks(album_dir) if album_dir is not None else None
        candidate.fits_existing_album = tracks is not None
        candidate.existing_album_track_count = len(tracks) if tracks is not None else None
        candidate.existing_album_tracks = tracks
        candidate.track_number_taken = tracks is not None and track_number_taken(candidate, tracks)
        folder_cover = find_folder_cover(album_dir) if album_dir is not None else None
        candidate.folder_cover = folder_cover.name if folder_cover is not None else None


def track_number_taken(candidate: TrackCandidate, tracks: list[ExistingAlbumTrack]) -> bool:
    """Whether another track in the album already has the Candidate's disc + track number. A
    missing disc number counts as disc 1 on both sides."""
    if candidate.track is None:
        return False
    disc = candidate.disc or 1
    return any(t.track == candidate.track and (t.disc or 1) == disc for t in tracks)
