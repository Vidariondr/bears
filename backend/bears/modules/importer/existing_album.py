"""Existing album resolution: where in the library a Candidate's album folder would be, according
to the configured layout template, and whether it already exists.

The album folder is the directory part of the path `accept` would render for that Candidate, so
detection follows the template (and its sanitization) exactly instead of assuming
`album_artist/album`. It is computed when a row is served rather than at match time, so it stays
correct after the template changes or other tracks are accepted into the album.
"""

from pathlib import Path
from typing import Any

from bears.core.library_layout import render_library_path
from bears.modules.importer.matcher import AUDIO_EXTENSIONS
from bears.modules.importer.schemas import TrackCandidate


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
        target = render_library_path(library_dir, template, layout_tags(candidate.model_dump(), source_path))
    except (KeyError, ValueError, IndexError):
        # A template referencing an unknown field, or rendering outside the library, has no
        # meaningful album folder; accept will surface the real error.
        return None
    album_dir = target.parent
    if album_dir == library_dir.resolve() or not album_dir.is_dir():
        return None
    return album_dir


def annotate_existing_album(
    candidates: list[TrackCandidate], library_dir: Path, template: str, source_path: Path
) -> None:
    """Set each Candidate's Existing album fields in place. Never reorders the list."""
    for candidate in candidates:
        album_dir = existing_album_dir(library_dir, template, candidate, source_path)
        candidate.fits_existing_album = album_dir is not None
        candidate.existing_album_track_count = (
            sum(1 for f in album_dir.iterdir() if f.suffix.lower() in AUDIO_EXTENSIONS)
            if album_dir is not None
            else None
        )
