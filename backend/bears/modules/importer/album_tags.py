"""What Accept album writes when the user changed it (`.scratch/album-review/spec.md`, "Edit
tags", "Separate artists of an edited track", "Tag by hand"): Edit tags laid over the chosen
Release's tags, and Tag by hand's form as tags. Pure; `album_review` uses it."""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bears.core.tags import TrackTags
from bears.modules.importer.folder_albums import is_disc_folder
from bears.modules.importer.schemas import (
    AlbumTagEdits,
    HandRow,
    HandTags,
    TrackCandidate,
)


def tag_edits(state: dict[str, Any]) -> AlbumTagEdits:
    return AlbumTagEdits.model_validate(state.get("tag_edits") or {})


def _laid_over(
    values: dict[str, Any], edited: dict[str, Any], name: str, names: str
) -> dict[str, Any]:
    """`values` with `edited` over them: an edited display name (`name`) without its own
    Separate artists (`names`) drops the old list, so Navidrome's split applies."""
    out = {**values, **edited}
    if name in edited and names not in edited:
        out[names] = []
    return out


def edited_album(values: dict[str, Any], edits: AlbumTagEdits) -> dict[str, Any]:
    """The Release's album-wide tags (album, album_artist, album_artists, year, ...) with the
    user's album edits over them."""
    return _laid_over(
        values, edits.album.model_dump(exclude_none=True), "album_artist", "album_artists"
    )


def edited_track(values: dict[str, Any], edits: AlbumTagEdits, key: str) -> dict[str, Any]:
    """One Release track's tags (title, artist, artists) with the user's edits of track `key`
    ("<disc>-<position>") over them."""
    track = edits.tracks.get(key)
    if track is None:
        return values
    return _laid_over(values, track.model_dump(exclude_none=True), "artist", "artists")


def tag_by_hand(state: dict[str, Any]) -> HandTags | None:
    hand = state.get("tag_by_hand")
    return HandTags.model_validate(hand) if hand is not None else None


# --- Tag by hand ------------------------------------------------------------------------------


@dataclass(frozen=True)
class HandFile:
    """What Tag by hand prefills a member's row from."""

    member_id: str
    path: Path
    tags: TrackTags
    best: TrackCandidate | None


def _folder_disc(path: Path) -> int | None:
    if not is_disc_folder(path.parent):
        return None
    digits = re.search(r"\d+", path.parent.name)
    return int(digits.group()) if digits else None


def prefilled_rows(files: list[HandFile]) -> list[HandRow]:
    """One row per file, from its own tags, else its best Candidate's. Discs come from the disc
    subfolder (else the disc tag); track numbers count up per disc in the files' order (their
    track tag, else their file name)."""
    rows = []
    for f in files:
        best = f.best
        rows.append(
            HandRow(
                member_id=f.member_id,
                disc=_folder_disc(f.path) or f.tags.disc,
                title=f.tags.title or (best.title if best else None) or f.path.stem,
                artist=f.tags.artist or (best.artist if best else None),
                artists=list(f.tags.artists or (best.artists if best else [])),
            )
        )
    order = sorted(
        range(len(files)),
        key=lambda i: (
            rows[i].disc or 1,
            files[i].tags.track is None,
            files[i].tags.track or 0,
            files[i].path.name.casefold(),
        ),
    )
    counted: dict[int, int] = {}
    for i in order:
        disc = rows[i].disc or 1
        counted[disc] = counted.get(disc, 0) + 1
        rows[i] = rows[i].model_copy(update={"track": counted[disc]})
    return rows


def with_rows_for(hand: HandTags, files: list[HandFile]) -> HandTags:
    """The stored form for the album's members now: a member that joined since gets a
    prefilled row; rows of members gone are dropped."""
    kept = {row.member_id: row for row in hand.rows}
    fresh = {r.member_id: r for r in prefilled_rows([f for f in files if f.member_id not in kept])}
    return hand.model_copy(
        update={"rows": [kept.get(f.member_id) or fresh[f.member_id] for f in files]}
    )


def _files(n: int) -> str:
    return "1 file" if n == 1 else f"{n} files"


def hand_blockers(hand: HandTags) -> list[str]:
    """What holds Accept album back in Tag by hand, for the user."""
    held = []
    untitled = sum(not (row.title or "").strip() for row in hand.rows)
    if untitled:
        held.append(f"{_files(untitled)} without a title")
    unnumbered = sum(row.track is None for row in hand.rows)
    if unnumbered:
        held.append(f"{_files(unnumbered)} without a track number")
    slots = Counter((row.disc or 1, row.track) for row in hand.rows if row.track is not None)
    shared = sum(n for n in slots.values() if n > 1)
    if shared:
        held.append(f"{shared} files on one track number")
    return held


def hand_tags(hand: HandTags, row: HandRow) -> TrackTags:
    """What Accept album writes in Tag by hand: the form's album fields and the file's row,
    with no Separate album artists (Navidrome splits the album artist)."""
    return TrackTags.from_mapping(
        {
            **hand.album.model_dump(),
            "album_artists": [],
            "disc": row.disc,
            "track": row.track,
            "title": row.title,
            "artist": row.artist,
            "artists": row.artists,
        }
    )
