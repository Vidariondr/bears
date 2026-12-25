"""In Library: whether the Library already has a Playlist or Search track, or a Search album.
Worked out on each read from the core Library tables (never stored, and never through the library
module, which may be off), so a track Accepted after its Playlist was stored shows In Library on
the next load."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import LibraryAlbum, LibraryTrack
from bears.core.library.grouping import normalised
from bears.core.library.same_track import match_key, same_track


class NotPickable(Exception):
    """A picked Playlist or Search track is already In Library (Redownload is the Library's);
    the message is for the user."""

    def __init__(self) -> None:
        super().__init__("This track is already in the Library.")


@dataclass(frozen=True)
class LibraryIndex:
    """The Library's tracks by recording MBID, and by artist + title (`match_key`) with each
    one's recording MBID, lowest Library track id first."""

    by_mbid: dict[str, int]
    by_name: dict[str, list[tuple[int, str | None]]]
    # Each Library track's format (its extension, e.g. "flac"), by id.
    formats: dict[int, str]

    def match(
        self, recording_mbid: str | None, artist: str | None, title: str | None
    ) -> int | None:
        """The Library track a Playlist track is (`same_track`: by recording MBID when both have
        one, otherwise by artist + title); the lowest id when several files are. None: not in the
        Library."""
        if recording_mbid and recording_mbid in self.by_mbid:
            return self.by_mbid[recording_mbid]
        key = match_key(artist, title)
        return next(
            (
                track_id
                for track_id, library_mbid in self.by_name.get(key, [])
                if same_track(recording_mbid, key, library_mbid, key)
            ),
            None,
        )


async def library_index(session: AsyncSession) -> LibraryIndex:
    by_mbid: dict[str, int] = {}
    by_name: dict[str, list[tuple[int, str | None]]] = {}
    formats: dict[int, str] = {}
    rows = await session.execute(
        select(
            LibraryTrack.id,
            LibraryTrack.musicbrainz_trackid,
            LibraryTrack.artist,
            LibraryTrack.title,
            LibraryTrack.format,
        ).order_by(LibraryTrack.id)
    )
    for track_id, mbid, artist, title, fmt in rows:
        formats[track_id] = fmt
        if mbid:
            by_mbid.setdefault(mbid, track_id)
        if title:
            by_name.setdefault(match_key(artist, title), []).append((track_id, mbid or None))
    return LibraryIndex(by_mbid, by_name, formats)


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
