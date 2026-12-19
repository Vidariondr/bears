"""The track modal's side of the Library: one track's tags and file, the edit its Save makes
(run through `bears.core.library_edits`, which does every write), and which tracks wait on a
Pending move."""

import asyncio
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.library import LibraryTrack
from bears.core.library.models import LibraryEditFile
from bears.core.library_edits import Edit, FileChange, moves
from bears.core.library_layout import UnusableLayoutError, layout_tags, render_library_path
from bears.core.settings_store import get_setting
from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags

# The tags the modal edits: every tag Bears writes (TrackTags but the read-only ISRC).
EDITABLE = (
    "title",
    "artist",
    "artists",
    "album",
    "album_artist",
    "album_artists",
    "track",
    "disc",
    "year",
    "musicbrainz_trackid",
    "musicbrainz_releasetrackid",
    "musicbrainz_albumid",
)


class TrackGoneError(LookupError):
    pass


def relative(path: str | Path) -> str:
    """A path as the user knows it: relative to the music folder when it is inside it."""
    try:
        return str(Path(path).relative_to(settings.library_dir))
    except ValueError:
        return str(path)


@dataclass(frozen=True)
class TrackDetail:
    id: int
    tags: dict[str, Any]  # every EDITABLE field (None when unset) plus the read-only isrc
    path: str  # relative to the music folder
    format: str
    bitrate: int | None
    length: float | None
    pending_move: str | None  # where a Pending move takes the file, relative


async def pending_moves(
    session: AsyncSession, track_ids: list[int] | None = None
) -> dict[int, str]:
    """Track id -> where its Pending move takes it (absolute)."""
    query = select(LibraryEditFile.track_id, LibraryEditFile.move_to).where(
        LibraryEditFile.outcome == moves.PENDING
    )
    if track_ids is not None:
        query = query.where(LibraryEditFile.track_id.in_(track_ids))
    return {track_id: move_to for track_id, move_to in await session.execute(query)}


async def get_track(session: AsyncSession, track_id: int) -> TrackDetail | None:
    row = await session.get(LibraryTrack, track_id, populate_existing=True)
    if row is None:
        return None
    tags: dict[str, Any] = {}
    for name in (*EDITABLE, "isrc"):
        value = getattr(row, name)
        if name in ("artists", "album_artists") and value is not None:
            value = json.loads(value)
        tags[name] = value
    move_to = (await pending_moves(session, [track_id])).get(track_id)
    return TrackDetail(
        id=row.id,
        tags=tags,
        path=relative(row.path),
        format=row.format,
        bitrate=row.bitrate,
        length=row.length,
        pending_move=relative(move_to) if move_to else None,
    )


def _read(path: Path) -> TrackTags | None:
    try:
        return read_tags(path)
    except (UnsupportedTagFormatError, OSError):
        return None


def _layout_path(template: str, tags: TrackTags, path: Path) -> Path | None:
    try:
        return render_library_path(
            settings.library_dir, template, layout_tags(tags.as_dict(), path)
        )
    except UnusableLayoutError:
        return None


async def track_edit(session: AsyncSession, track_id: int, values: dict[str, Any]) -> Edit:
    """The edit the modal's Save makes: `values` sets each field it names; a blank (None, "",
    empty list) clears it. The file moves when the new tags put it somewhere else under the
    layout template (a Pending move when Navidrome is there)."""
    row = await session.get(LibraryTrack, track_id)
    if row is None:
        raise TrackGoneError(track_id)
    blank = {k for k, v in values.items() if v is None or v == "" or v == []}
    tags = TrackTags.from_mapping({k: v for k, v in values.items() if k not in blank})
    path = Path(row.path)
    current = await asyncio.to_thread(_read, path) or TrackTags()
    result = current.merged_with(tags)
    result = replace(result, **dict.fromkeys(blank))
    template = await get_setting(session, "library.layout_template")
    relayout = _layout_path(template, result, path) != _layout_path(template, current, path)
    name = row.title or path.stem
    return Edit(
        f"Edit “{name}”",
        (FileChange(track_id, tags=tags, clear=frozenset(blank), relayout=relayout),),
    )
