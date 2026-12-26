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


@dataclass(frozen=True)
class LibraryIndex:
    """The Library's tracks by recording MBID, and under each (artist, title) pair of their
    `song_name` with each one's recording MBID, lowest Library track id first."""

    by_mbid: dict[str, int]
    by_name: dict[tuple[str, str], list[tuple[int, str | None]]]
    # Each Library track's format (its extension, e.g. "flac"), by id.
    formats: dict[int, str]

    @classmethod
    def of(cls, tracks: Iterable[IndexedTrack]) -> "LibraryIndex":
        by_mbid: dict[str, int] = {}
        by_name: dict[tuple[str, str], list[tuple[int, str | None]]] = {}
        formats: dict[int, str] = {}
        for track in sorted(tracks, key=lambda t: t.id):
            formats[track.id] = track.format
            if track.recording_mbid:
                by_mbid.setdefault(track.recording_mbid, track.id)
            name = song_name(track.artist, track.title, track.separate_artists)
            for key in name.pairs():
                by_name.setdefault(key, []).append((track.id, track.recording_mbid or None))
        return cls(by_mbid, by_name, formats)

    def match(
        self, recording_mbid: str | None, artist: str | None, title: str | None
    ) -> int | None:
        """The Library track a Playlist or Search track is: by recording MBID when the Library
        has it; otherwise the same song by name (`same_song`: a shared credited artist and the
        same title), except a file whose own recording MBID differs. The lowest id when several
        files are. None: not in the Library."""
        if recording_mbid and recording_mbid in self.by_mbid:
            return self.by_mbid[recording_mbid]
        return min(
            (
                track_id
                for key in song_name(artist, title).pairs()
                for track_id, library_mbid in self.by_name.get(key, [])
                if not (recording_mbid and library_mbid and recording_mbid != library_mbid)
            ),
            default=None,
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
        )
    )
    return LibraryIndex.of(
        IndexedTrack(track_id, mbid, artist, json.loads(artists) if artists else None, title, fmt)
        for track_id, mbid, artist, artists, title, fmt in rows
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
