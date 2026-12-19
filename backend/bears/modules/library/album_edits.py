"""Edit album: the album-level fields of every track of an album, as one edit through
`bears.core.library_edits` (all or nothing, one PID prompt, one Undo entry, two-step moves)."""

import asyncio
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import LibraryAlbum, LibraryTrack
from bears.core.library_edits import Edit, FileChange
from bears.core.settings_store import get_setting
from bears.core.tags import TrackTags
from bears.modules.library.track_edits import _layout_path, _read

# musicbrainz_albumid is left to Write Release to files (Library ticket 24).
ALBUM_FIELDS = ("album", "album_artist", "album_artists", "year")


class AlbumGoneError(LookupError):
    pass


@dataclass(frozen=True)
class AlbumField:
    value: Any  # the tracks' common value; None when unset or mixed
    mixed: bool  # the tracks differ: left alone unless typed in


async def _tracks(session: AsyncSession, album_id: int) -> list[LibraryTrack]:
    album = await session.get(LibraryAlbum, album_id, populate_existing=True)
    if album is None:
        raise AlbumGoneError(album_id)
    rows = list(
        await session.scalars(
            select(LibraryTrack)
            .where(LibraryTrack.album_key == album.key)
            .order_by(LibraryTrack.disc, LibraryTrack.track, LibraryTrack.id)
            .execution_options(populate_existing=True)
        )
    )
    if not rows:
        raise AlbumGoneError(album_id)
    return rows


async def album_fields(session: AsyncSession, album_id: int) -> dict[str, AlbumField]:
    """Each album-level field as the album's tracks have it."""
    rows = await _tracks(session, album_id)
    out = {}
    for name in ALBUM_FIELDS:
        values = [getattr(row, name) for row in rows]
        if name == "album_artists":
            values = [json.loads(v) if v is not None else None for v in values]
        first = values[0]
        mixed = any(v != first for v in values)
        out[name] = AlbumField(None if mixed else first, mixed)
    return out


async def album_edit(session: AsyncSession, album_id: int, values: dict[str, Any]) -> Edit:
    """The edit Edit album's Save makes: `values` sets each field it names on every track (a
    blank clears it). Each file moves when its new tags put it somewhere else under the layout
    template."""
    rows = await _tracks(session, album_id)
    blank = {k for k, v in values.items() if v is None or v == "" or v == []}
    tags = TrackTags.from_mapping({k: v for k, v in values.items() if k not in blank})
    template = await get_setting(session, "library.layout_template")
    changes = []
    for row in rows:
        path = Path(row.path)
        current = await asyncio.to_thread(_read, path) or TrackTags()
        result = replace(current.merged_with(tags), **dict.fromkeys(blank))
        relayout = _layout_path(template, result, path) != _layout_path(template, current, path)
        changes.append(FileChange(row.id, tags=tags, clear=frozenset(blank), relayout=relayout))
    name = rows[0].album or "Unknown album"
    return Edit(f"Edit album “{name}”", tuple(changes))


async def album_of(session: AsyncSession, track_id: int) -> int | None:
    """The id of the album a track is on now (an edit can give the album a new id)."""
    return await session.scalar(
        select(LibraryAlbum.id)
        .join(LibraryTrack, LibraryTrack.album_key == LibraryAlbum.key)
        .where(LibraryTrack.id == track_id)
    )
