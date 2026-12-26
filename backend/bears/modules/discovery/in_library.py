"""In Library: whether the Library already has a Playlist or Search track, or a Search album.
Worked out on each read from the core Library tables (never stored, and never through the library
module, which may be off), so a track Accepted after its Playlist was stored shows In Library on
the next load."""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import LibraryAlbum, LibraryTrack
from bears.core.library.grouping import normalised
from bears.core.library.matching import LENGTH_TOLERANCE
from bears.core.library.same_song import song_name
from bears.core.library.same_track import match_key


class NotPickable(Exception):
    """A picked Playlist or Search track is already In Library (Redownload is the Library's);
    the message is for the user."""

    def __init__(self) -> None:
        super().__init__("This track is already in the Library.")


class IndexedTrack(NamedTuple):
    """What In Library reads of one Library track."""

    id: int
    recording_mbid: str | None
    artist: str | None
    separate_artists: Sequence[str] | None
    title: str | None
    format: str
    # Seconds.
    length: float | None = None


class _Named(NamedTuple):
    """A Library track as `LibraryIndex.by_name` lists it."""

    id: int
    recording_mbid: str | None
    length: float | None


@dataclass(frozen=True)
class LibraryIndex:
    """The Library's tracks by recording MBID, and under each (artist, title) pair of their
    `song_name` with each one's recording MBID and length, lowest Library track id first."""

    by_mbid: dict[str, int]
    by_name: dict[tuple[str, str], list[_Named]]
    # Each Library track's format (its extension, e.g. "flac"), by id.
    formats: dict[int, str]

    @classmethod
    def of(cls, tracks: Iterable[IndexedTrack]) -> "LibraryIndex":
        by_mbid: dict[str, int] = {}
        by_name: dict[tuple[str, str], list[_Named]] = {}
        formats: dict[int, str] = {}
        for track in sorted(tracks, key=lambda t: t.id):
            formats[track.id] = track.format
            if track.recording_mbid:
                by_mbid.setdefault(track.recording_mbid, track.id)
            name = song_name(track.artist, track.title, track.separate_artists)
            for key in name.pairs():
                by_name.setdefault(key, []).append(
                    _Named(track.id, track.recording_mbid or None, track.length)
                )
        return cls(by_mbid, by_name, formats)

    def match(
        self,
        recording_mbid: str | None,
        artist: str | None,
        title: str | None,
        duration: float | None = None,
    ) -> int | None:
        """The Library track a Playlist or Search track (`duration` in seconds) is: by recording
        MBID when the Library has it; otherwise the same song by name (`same_song`: a shared
        credited artist and the same title). A file whose own recording MBID differs is another
        recording, often another edition's take of the song: it counts only when both lengths
        are known and within `LENGTH_TOLERANCE`, which keeps out a live take or an edit. The
        lowest id when several files are. None: not in the Library."""
        if recording_mbid and recording_mbid in self.by_mbid:
            return self.by_mbid[recording_mbid]
        return min(
            (
                track.id
                for key in song_name(artist, title).pairs()
                for track in self.by_name.get(key, [])
                if _same_recording_or_length(recording_mbid, duration, track)
            ),
            default=None,
        )


def _same_recording_or_length(
    recording_mbid: str | None, duration: float | None, track: _Named
) -> bool:
    if not (recording_mbid and track.recording_mbid) or recording_mbid == track.recording_mbid:
        return True
    return (
        duration is not None
        and track.length is not None
        and abs(duration - track.length) <= LENGTH_TOLERANCE
    )


async def library_index(session: AsyncSession) -> LibraryIndex:
    rows = await session.execute(
        select(
            LibraryTrack.id,
            LibraryTrack.musicbrainz_trackid,
            LibraryTrack.artist,
            LibraryTrack.artists,
            LibraryTrack.title,
            LibraryTrack.format,
            LibraryTrack.length,
        )
    )
    return LibraryIndex.of(
        IndexedTrack(
            track_id, mbid, artist, json.loads(artists) if artists else None, title, fmt, length
        )
        for track_id, mbid, artist, artists, title, fmt, length in rows
    )


@dataclass(frozen=True)
class LibraryAlbums:
    """The Library's albums by album artist + album title, and its album artists, normalised as
    track matching is (`match_key`, `normalised`): what marks Search cards In Library without a
    per-album Deezer call. Another edition's title ("Doolittle (Remastered)") doesn't match."""

    albums: frozenset[str]
    artists: frozenset[str]

    def has_album(self, album_artist: str | None, title: str | None) -> bool:
        return match_key(album_artist, title) in self.albums

    def has_artist(self, name: str | None) -> bool:
        return bool(normalised(name)) and normalised(name) in self.artists


async def library_albums(session: AsyncSession) -> LibraryAlbums:
    rows = (await session.execute(select(LibraryAlbum.album_artist, LibraryAlbum.album))).all()
    return LibraryAlbums(
        albums=frozenset(match_key(artist, album) for artist, album in rows if album),
        artists=frozenset(normalised(artist) for artist, _ in rows if normalised(artist)),
    )
