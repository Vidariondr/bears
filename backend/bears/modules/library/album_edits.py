"""Edit album: the album-level fields of every track of an album, as one edit through
`bears.core.library_edits` (all or nothing, one PID prompt, one Undo entry, two-step moves)."""

import asyncio
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import (
    LibraryAlbum,
    LibraryTrack,
    load_tracklist,
    match_tracks,
    release_link,
)
from bears.core.library_edits import Edit, FileChange
from bears.core.settings_store import get_setting
from bears.core.tags import TrackTags
from bears.modules.library.track_edits import _layout_path, _read

# musicbrainz_albumid is written by Write Release to files (below).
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
    return Edit(f"Edit album “{name}”", tuple(changes), carry_companions=True, prune_folders=True)


async def album_of(session: AsyncSession, track_id: int) -> int | None:
    """The id of the album a track is on now (an edit can give the album a new id)."""
    return await session.scalar(
        select(LibraryAlbum.id)
        .join(LibraryTrack, LibraryTrack.album_key == LibraryAlbum.key)
        .where(LibraryTrack.id == track_id)
    )


# --- Write Release to files -------------------------------------------------------------------


class ReleaseNotWritable(ValueError):
    """The album has no hand link to a MusicBrainz Release. The message is for the user."""


@dataclass(frozen=True)
class ReleaseWrite:
    edit: Edit
    matched: int  # tracks that get their release track id too
    unmatched: int  # tracks not on the Release: they get only the album id
    notes: list[str]  # plain words, beside the engine's PID messages


async def write_release(session: AsyncSession, album_id: int) -> ReleaseWrite:
    """The edit "Write Release to files" makes on a hand-linked MusicBrainz album: the Release id
    (`musicbrainz_albumid`) on every track and, on each track the matcher pairs with a release
    track, its release track id. Ids only, never album name or year (Library ticket 03 point 5).
    The tracklist comes from the cache, else is fetched (`TracklistUnavailable`)."""
    rows = await _tracks(session, album_id)
    key = rows[0].album_key
    link = await release_link(session, key)
    if link is None:
        raise ReleaseNotWritable("This album has no Release linked.")
    if link.origin != "hand":
        raise ReleaseNotWritable("This album's files already carry its Release.")
    if link.source != "musicbrainz":
        raise ReleaseNotWritable("Only a MusicBrainz Release's ids can be written to the files.")
    tracklist = await load_tracklist(session, key)
    rows = await _tracks(session, album_id)  # load_tracklist commits
    release_track_ids = {
        track.id: release_track.release_track_id
        for release_track, track in match_tracks(rows, tracklist.tracks).matches
        if release_track.release_track_id
    }
    template = await get_setting(session, "library.layout_template")
    changes = []
    new_track_ids = 0
    for row in rows:
        tags = TrackTags(
            musicbrainz_albumid=link.release_id,
            musicbrainz_releasetrackid=release_track_ids.get(row.id),
        )
        if tags.musicbrainz_releasetrackid not in (None, row.musicbrainz_releasetrackid):
            new_track_ids += 1
        path = Path(row.path)
        current = await asyncio.to_thread(_read, path) or TrackTags()
        relayout = _layout_path(template, current.merged_with(tags), path) != _layout_path(
            template, current, path
        )
        changes.append(FileChange(row.id, tags=tags, relayout=relayout))

    matched = len(release_track_ids)
    unmatched = len(rows) - matched
    notes = []
    if new_track_ids:
        notes.append(
            (
                "1 track gets its release track id, which Navidrome then knows it by; its "
                "favorites, ratings and playlist entries stay with it."
            )
            if new_track_ids == 1
            else (
                f"{new_track_ids} tracks get their release track id, which Navidrome then knows "
                "them by; their favorites, ratings and playlist entries stay with them."
            )
        )
    if unmatched:
        notes.append(
            "1 track isn't on the Release: it gets only the album id."
            if unmatched == 1
            else f"{unmatched} tracks aren't on the Release: they get only the album id."
        )
    name = rows[0].album or "Unknown album"
    return ReleaseWrite(
        Edit(
            f"Write Release to “{name}”",
            tuple(changes),
            carry_companions=True,
            prune_folders=True,
        ),
        matched,
        unmatched,
        notes,
    )
