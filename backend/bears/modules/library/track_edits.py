"""The track modal's side of the Library: one track's tags and file, the edit its Save makes
(run through `bears.core.library_edits`, which does every write), and which tracks wait on a
Pending move."""

import asyncio
import json
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.library import (
    LibraryAlbum,
    LibraryTrack,
    cached_tracklist,
    match_tracks,
    release_link,
)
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
    "genre",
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
        if name in ("artists", "album_artists", "genre") and value is not None:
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
        carry_companions=True,
        prune_folders=True,
    )


# --- Move to album ----------------------------------------------------------------------------

# The tags that make a track part of an album (ticket 03 point 5): copied from the target album.
ALBUM_LEVEL = ("album", "album_artist", "album_artists", "year", "musicbrainz_albumid")


class AlbumGoneError(LookupError):
    """The album is no longer in the Library (`ALBUM_GONE` says so to the user)."""


ALBUM_GONE = "This album is no longer in your library."


@dataclass(frozen=True)
class AlbumMove:
    edit: Edit
    warnings: list[str]  # plain words, e.g. the track number is taken there


def _most_common(values):
    counts = Counter(v for v in values if v is not None)
    return counts.most_common(1)[0][0] if counts else None


async def move_to_album(session: AsyncSession, track_id: int, album_id: int) -> AlbumMove:
    """The edit "Move to album" makes: the track takes the target album's album-level tags (as
    its files carry them) and moves to its layout path. Its track and disc number come from the
    target's cached Release tracklist when the track is one of its Missing tracks (and then its
    release track id too, from a MusicBrainz Release). Otherwise the track number stays and the
    release track id is cleared; the disc becomes the album's when all its other tracks share
    one (a blank counting as disc 1), or else stays, with a warning when it is blank. A warning
    also says when the track number is already taken on the disc the track will have."""
    row = await session.get(LibraryTrack, track_id)
    if row is None:
        raise TrackGoneError(track_id)
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        raise AlbumGoneError(album_id)
    members = await session.scalars(select(LibraryTrack).where(LibraryTrack.album_key == album.key))
    others = [t for t in members if t.id != track_id]

    values: dict[str, Any] = {}
    for name in ALBUM_LEVEL:
        value = _most_common(getattr(t, name) for t in others)
        if name == "album_artists" and value is not None:
            value = json.loads(value)
        values[name] = value
    if values["album_artist"] is None:
        # Such an album is grouped by its track artist: name it, so the track joins all the same.
        values["album_artist"] = _most_common(t.artist for t in others)

    values["musicbrainz_releasetrackid"] = None
    title = row.title or Path(row.path).stem
    where = album.album or "this album"
    warnings: list[str] = []
    fit = await _missing_track_fit(session, album.key, others, row)
    if fit is not None:
        values["disc"], values["track"], values["musicbrainz_releasetrackid"] = fit
    else:
        # A blank disc counts as disc 1, as the taken-check below counts it.
        discs = {t.disc or 1 for t in others}
        if len(discs) == 1:
            # A single-disc album: the track joins its disc (blank only when all are blank), so
            # Navidrome shows no stray "Disc 0" or "Disc 2" beside it.
            values["disc"] = max((t.disc for t in others if t.disc is not None), default=None)
        elif len(discs) > 1 and row.disc is None:
            warnings.append(
                f"“{title}” has no disc number, so Navidrome will show it as Disc 0 in “{where}”. "
                "Set one in the track's Disc field after the move."
            )
        disc = values.get("disc", row.disc)
        if row.track is not None and any(
            (t.disc or 1, t.track) == (disc or 1, row.track) for t in others
        ):
            warnings.append(f"Track {row.track} is already taken in “{where}”.")

    edit = await track_edit(session, track_id, values)
    label = f"Move “{title}” to “{album.album or 'Unknown album'}”"
    return AlbumMove(replace(edit, label=label), warnings)


async def _missing_track_fit(
    session: AsyncSession, key: str, others: list[LibraryTrack], row: LibraryTrack
) -> tuple[int, int, str | None] | None:
    """(disc, track, release track id) of the target's Missing track this track is, if any."""
    tracklist = await cached_tracklist(session, key)
    if tracklist is None:
        return None
    missing = match_tracks(others, tracklist.tracks).missing
    matches = match_tracks([row], missing).matches
    if not matches:
        return None
    ((release_track, _),) = matches
    link = await release_link(session, key)
    musicbrainz = link is not None and link.source == "musicbrainz"
    return (
        release_track.disc,
        release_track.position,
        release_track.release_track_id if musicbrainz else None,
    )
