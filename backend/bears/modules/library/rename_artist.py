"""Rename artist (Library ticket 09): every whole-name credit of an artist, Library-wide, as one
edit through `bears.core.library_edits` (all or nothing, one Undo entry, retags then one
Navidrome scan then the moves). Track and album artist strings are split by Navidrome's rules
(`settings.navidrome_artist_split`), each part equal to the old name (case-sensitive) replaced
and the separators kept; every Separate artists entry equal to it is replaced too. Renaming onto
a name the Library already has merges the two. Several old names (Spelled two ways, library-backlog
03) are renamed in the same edit. MusicBrainz artist ids are left alone."""

import asyncio
import json
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.library import LibraryAlbum, LibraryTrack
from bears.core.library_edits import Edit, EditPreview, FileChange, preview
from bears.core.settings_store import library_layout
from bears.core.tags import TrackTags, retag_pid_impact
from bears.modules.library import service
from bears.modules.library.track_edits import _layout_path, _read

NOTHING_CREDITED = "No track in your library credits this artist."
SAME_NAME = "Type the artist's new name."


class RenameRefused(ValueError):
    """The rename can't even be previewed. The message is for the user."""


def renamed_display(
    value: str | None, old: Collection[str], new: str, rules: list[str]
) -> str | None:
    """An artist or album artist string with each part (as Navidrome's split `rules` cut it,
    ignoring case) equal to one of the `old` names replaced by `new`, the separators kept."""
    if not value:
        return value
    separators = [re.escape(rule) for rule in rules if rule]
    pieces = (
        re.split(f"({'|'.join(separators)})", value, flags=re.IGNORECASE) if separators else [value]
    )
    return "".join(
        piece.replace(piece.strip(), new) if i % 2 == 0 and piece.strip() in old else piece
        for i, piece in enumerate(pieces)
    )


def renamed_separate(names: list[str] | None, old: Collection[str], new: str) -> list[str] | None:
    """A Separate artists list with every entry equal to one of the `old` names renamed (a name
    already there isn't listed twice)."""
    if names is None:
        return None
    return list(dict.fromkeys(new if name in old else name for name in names))


@dataclass(frozen=True)
class CreditChange:
    old: str
    new: str


@dataclass(frozen=True)
class AlbumCredits:
    album_id: int | None
    album: str | None
    album_artist: str | None
    album_comment: str | None  # the release comment, shown after the album's name
    changes: list[CreditChange]  # every distinct string changed on the album's tracks


@dataclass(frozen=True)
class Merge:
    name: str
    albums: int  # albums crediting the existing name


@dataclass(frozen=True)
class RenamePlan:
    edit: Edit
    preview: EditPreview
    albums: list[AlbumCredits]
    merges_with: Merge | None
    new_album_ids: int  # albums whose Navidrome id changes (their star moves to the new one)
    moving: int  # tracks that move to another path
    messages: list[str]  # the prompt, in plain words


def _shown(value: str | list[str] | None) -> str:
    return "; ".join(value) if isinstance(value, list) else value or ""


def _row_tags(row: LibraryTrack) -> TrackTags:
    return TrackTags.from_mapping(
        {
            "artist": row.artist,
            "album_artist": row.album_artist,
            "artists": json.loads(row.artists) if row.artists else None,
            "album_artists": json.loads(row.album_artists) if row.album_artists else None,
        }
    )


def _quoted(names: Sequence[str]) -> str:
    return ", ".join(f"“{name}”" for name in names)


async def plan_rename(
    session: AsyncSession, old: str, new: str, also: Sequence[str] = ()
) -> RenamePlan:
    """What renaming `old` (and every name in `also`, in the same edit) to `new` would do.
    Raises RenameRefused when there's nothing to rename."""
    new = new.strip()
    olds = [name for name in dict.fromkeys([old, *also]) if name != new]
    if not new or not olds:
        raise RenameRefused(SAME_NAME)
    found: dict[int, LibraryTrack] = {}
    for name in olds:
        found.update((row.id, row) for row in await service.credited_tracks(session, name))
    if not found:
        raise RenameRefused(NOTHING_CREDITED)
    rows = sorted(found.values(), key=lambda t: (t.album_key, t.disc or 0, t.track or 0, t.path))
    rules = settings.navidrome_artist_split
    layout = await library_layout(session)

    changes: list[FileChange] = []
    by_album: dict[str, list[CreditChange]] = {}
    rekeyed: set[str] = set()
    for row in rows:
        path = Path(row.path)
        current = await asyncio.to_thread(_read, path)
        base = current or _row_tags(row)
        values: dict = {}
        befores: dict = {}
        for name in ("artist", "album_artist"):
            befores[name] = getattr(base, name)
            value = renamed_display(befores[name], olds, new, rules)
            if value != befores[name]:
                values[name] = value
        for name in ("artists", "album_artists"):
            separate = getattr(base, name)
            befores[name] = list(separate) if separate is not None else None
            value = renamed_separate(befores[name], olds, new)
            if value != befores[name]:
                values[name] = value
        if not values:
            continue
        tags = TrackTags.from_mapping(values)
        result = (current or TrackTags()).merged_with(tags)
        relayout = current is None or _layout_path(layout, result, path) != _layout_path(
            layout, current, path
        )
        changes.append(FileChange(row.id, tags=tags, relayout=relayout))
        if current is not None and retag_pid_impact(current, result).album.changes:
            rekeyed.add(row.album_key)
        album = by_album.setdefault(row.album_key, [])
        for name, value in values.items():
            change = CreditChange(_shown(befores[name]), _shown(value))
            if change not in album:
                album.append(change)

    edit = Edit(
        f"Rename artist {_quoted(olds)} to “{new}”",
        tuple(changes),
        carry_companions=True,
        prune_folders=True,
    )
    shown = await preview(edit)

    albums = {
        a.key: a
        for a in await session.scalars(select(LibraryAlbum).where(LibraryAlbum.key.in_(by_album)))
    }
    album_credits = [
        AlbumCredits(
            album_id=albums[key].id if key in albums else None,
            album=albums[key].album if key in albums else None,
            album_artist=albums[key].album_artist if key in albums else None,
            album_comment=albums[key].album_comment if key in albums else None,
            changes=credit_changes,
        )
        for key, credit_changes in by_album.items()
    ]
    album_credits.sort(key=lambda a: ((a.album_artist or "").lower(), (a.album or "").lower()))

    existing = await service.credited_tracks(session, new)
    merge = Merge(new, len({t.album_key for t in existing})) if existing else None
    moving = [f for f in shown.files if f.new_path != f.path]

    messages = [
        f"“{olds[0]}” gets a new id in Navidrome (an artist's id comes from its name), so its star "
        "there is lost."
        if len(olds) == 1
        else f"{_quoted(olds)} get new ids in Navidrome (an artist's id comes from its name), so "
        "their stars there are lost."
    ]
    if rekeyed:
        messages.append(
            "1 album gets a new id; its star moves with it."
            if len(rekeyed) == 1
            else f"{len(rekeyed)} albums get a new id; their stars move with them."
        )
    if moving:
        waits = " once Navidrome has rescanned" if any(f.move_waits for f in moving) else ""
        tracks = "1 track moves" if len(moving) == 1 else f"{len(moving)} tracks move"
        messages.append(f"{tracks} to a new folder{waits}.")
    return RenamePlan(
        edit=edit,
        preview=replace(shown, messages=messages),
        albums=album_credits,
        merges_with=merge,
        new_album_ids=len(rekeyed),
        moving=len(moving),
        messages=messages,
    )
