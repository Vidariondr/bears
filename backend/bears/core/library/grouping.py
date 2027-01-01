"""Album grouping and Scattered detection: pure functions of the tracks' tags and paths."""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from bears.config import settings
from bears.core.tallies import most_common


def normalised(value: str | None) -> str:
    """A name as Bears compares it: NFKC, casefolded, whitespace collapsed ("" for None)."""
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


# Navidrome's default `Scanner.ArtistJoiner`: how it joins Separate album artists into the album
# artist it shows when the file has no album artist tag.
_NAVIDROME_ARTIST_JOINER = " • "


class _ArtistTags(Protocol):
    album_artist: str | None
    album_artists: Sequence[str] | None
    artist: str | None
    artists: Sequence[str] | None


class _AlbumTags(_ArtistTags, Protocol):
    musicbrainz_albumid: str | None
    album: str | None
    album_comment: str | None


def album_artist_name(tags: _ArtistTags, rules: Iterable[str] | None = None) -> str | None:
    """The album artist Navidrome shows for a file, and hashes into the album PID's
    `albumartistid` (docs/navidrome-pid.md, "Album artist"): the album artist tag, else the
    Separate album artists joined, else the first track artist (its Separate artists, else the
    artist tag cut by the split `rules`, default `settings.navidrome_artist_split`); None when
    the file names no artist. The grouping, the folder layout and the PID check all follow this
    order (`tests/core/test_album_artist_rule.py`)."""
    if tags.album_artist and tags.album_artist.strip():
        return tags.album_artist
    if tags.album_artists:
        return _NAVIDROME_ARTIST_JOINER.join(tags.album_artists)
    names = artist_names(
        tags.artist,
        tags.artists,
        settings.navidrome_artist_split if rules is None else rules,
    )
    return names[0] if names else None


def album_key(
    musicbrainz_albumid: str | None,
    album_artist: str | None,
    album: str | None,
    album_comment: str | None = None,
) -> str:
    """Which album a track belongs to, grouped like Navidrome's default album PID
    (`musicbrainz_albumid|albumartistid,album,albumversion`): the release id when the file has
    one, else the album artist (`album_artist_name`'s), album and release comment
    (`albumversion`, `TrackTags.album_comment`), normalised so case and spacing don't split an
    album. A track with no comment (or only whitespace) keeps the key it had before the comment
    counted (#24), so of two editions the plain one stays the album it was."""
    if musicbrainz_albumid and musicbrainz_albumid.strip():
        return f"mbid:{musicbrainz_albumid.strip().lower()}"
    key = f"tags:{normalised(album_artist)}\x1f{normalised(album)}"
    comment = normalised(album_comment)
    return f"{key}\x1f{comment}" if comment else key


def album_key_of(tags: _AlbumTags) -> str:
    """`album_key` for a file tagged `tags`."""
    return album_key(
        tags.musicbrainz_albumid, album_artist_name(tags), tags.album, tags.album_comment
    )


@dataclass(frozen=True)
class AlbumTrack:
    """What grouping needs to know of one track."""

    path: str
    disc: int | None
    album: str | None
    album_artist: str | None
    year: int | None
    album_comment: str | None = None


@dataclass(frozen=True)
class AlbumSummary:
    album: str | None
    album_artist: str | None
    year: int | None
    track_count: int
    scattered_folders: list[str] | None  # None: not Scattered
    # The release comment ("Streaming release") shown after the album's name; None: none.
    album_comment: str | None = None


def scattered_folders(tracks: Iterable[AlbumTrack]) -> list[str] | None:
    """The folders an album's tracks sit in when they don't share one album folder, else None.
    Sibling folders under one parent that each hold the tracks of a single, different disc
    number (by disc tag, not folder name) count as one album folder. Never judged from the
    layout template."""
    discs_by_folder: dict[str, set[int | None]] = defaultdict(set)
    for track in tracks:
        discs_by_folder[str(Path(track.path).parent)].add(track.disc)
    if len(discs_by_folder) <= 1:
        return None
    parents = {Path(folder).parent for folder in discs_by_folder}
    single_discs = [discs for discs in discs_by_folder.values() if len(discs) == 1]
    if len(parents) == 1 and len(single_discs) == len(discs_by_folder):
        discs = [next(iter(d)) for d in single_discs]
        if None not in discs and len(set(discs)) == len(discs):
            return None
    return sorted(discs_by_folder)


def summarise_album(tracks: list[AlbumTrack]) -> AlbumSummary:
    return AlbumSummary(
        album=most_common(t.album for t in tracks),
        album_artist=most_common(t.album_artist for t in tracks),
        year=most_common(t.year for t in tracks),
        track_count=len(tracks),
        scattered_folders=scattered_folders(tracks),
        album_comment=most_common((t.album_comment or "").strip() or None for t in tracks),
    )


def artist_names(
    display: str | None, separate: Iterable[str] | None, rules: Iterable[str]
) -> list[str]:
    """The artists Navidrome makes of one Artist / Album artist value: its Separate artists when
    the file has them, else the display string cut by Navidrome's split `rules`
    (`settings.navidrome_artist_split`, matched ignoring case), each part trimmed, empty ones
    dropped."""
    if separate:
        return [name for name in separate if name.strip()]
    if not display:
        return []
    separators = [re.escape(rule) for rule in rules if rule]
    parts = (
        re.split("|".join(separators), display, flags=re.IGNORECASE) if separators else [display]
    )
    return [part.strip() for part in parts if part.strip()]
