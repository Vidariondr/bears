"""In Library: whether the Library already has a Playlist track. Worked out on each read from the
core Library tables (never stored, and never through the library module, which may be off), so a
track Accepted after its Playlist was stored shows In Library on the next load."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import LibraryTrack
from bears.core.library.same_track import match_key, same_track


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
