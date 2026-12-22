"""In Library: whether the Library already has a Playlist track. Worked out on each read from the
core Library tables (never stored, and never through the library module, which may be off), so a
track Accepted after its Playlist was stored shows In Library on the next load."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import LibraryTrack
from bears.core.library.same_track import match_key


@dataclass(frozen=True)
class LibraryIndex:
    """The Library's tracks by recording MBID and by artist + title (`match_key`), each pointing
    at a Library track id (the lowest, when several files are the same track)."""

    by_mbid: dict[str, int]
    by_name: dict[str, int]

    def match(
        self, recording_mbid: str | None, artist: str | None, title: str | None
    ) -> int | None:
        """The Library track a Playlist track is: by recording MBID first, otherwise by artist +
        title. None: not in the Library."""
        if recording_mbid and recording_mbid in self.by_mbid:
            return self.by_mbid[recording_mbid]
        return self.by_name.get(match_key(artist, title))


async def library_index(session: AsyncSession) -> LibraryIndex:
    by_mbid: dict[str, int] = {}
    by_name: dict[str, int] = {}
    rows = await session.execute(
        select(
            LibraryTrack.id,
            LibraryTrack.musicbrainz_trackid,
            LibraryTrack.artist,
            LibraryTrack.title,
        ).order_by(LibraryTrack.id)
    )
    for track_id, mbid, artist, title in rows:
        if mbid:
            by_mbid.setdefault(mbid, track_id)
        if title:
            by_name.setdefault(match_key(artist, title), track_id)
    return LibraryIndex(by_mbid, by_name)
