"""Album grouping and Scattered detection: pure functions of the tracks' tags and paths."""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


def _normalised(value: str | None) -> str:
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def album_key(
    musicbrainz_albumid: str | None,
    album_artist: str | None,
    artist: str | None,
    album: str | None,
) -> str:
    """Which album a track belongs to, grouped like Navidrome's default album PID
    (`musicbrainz_albumid|albumartistid,album,albumversion`): the release id when the file has
    one, else the album artist (the artist standing in when there is none) and album, normalised
    so case and spacing don't split an album."""
    if musicbrainz_albumid and musicbrainz_albumid.strip():
        return f"mbid:{musicbrainz_albumid.strip().lower()}"
    return f"tags:{_normalised(album_artist or artist)}\x1f{_normalised(album)}"


@dataclass(frozen=True)
class AlbumTrack:
    """What grouping needs to know of one track."""

    path: str
    disc: int | None
    album: str | None
    album_artist: str | None
    year: int | None


@dataclass(frozen=True)
class AlbumSummary:
    album: str | None
    album_artist: str | None
    year: int | None
    track_count: int
    scattered_folders: list[str] | None  # None: not Scattered


def _most_common(values: Iterable):
    counts = Counter(v for v in values if v is not None)
    return counts.most_common(1)[0][0] if counts else None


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
        album=_most_common(t.album for t in tracks),
        album_artist=_most_common(t.album_artist for t in tracks),
        year=_most_common(t.year for t in tracks),
        track_count=len(tracks),
        scattered_folders=scattered_folders(tracks),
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
