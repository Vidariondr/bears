"""Reading Library albums by album key, for code outside the Library screens (the importer's
Existing album). Takes the caller's session: the tables are core, so this works whether or not
the library module is enabled."""

import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library.grouping import normalised
from bears.core.library.models import LibraryAlbum, LibraryTrack


@dataclass(frozen=True)
class AlbumInLibrary:
    key: str
    # The album's folder: the one its tracks share (the common parent of per-disc folders),
    # or the first folder of a Scattered album.
    folder: Path
    tracks: list[LibraryTrack]
    # The album's name (the most common of its tracks').
    album: str | None = None
    # The release comment it shows after its name; None: none.
    album_comment: str | None = None


def _album_folder(album: LibraryAlbum, tracks: list[LibraryTrack]) -> Path:
    if album.scattered and album.scattered_folders:
        return Path(json.loads(album.scattered_folders)[0])
    folders = sorted({Path(t.path).parent for t in tracks})
    return folders[0] if len(folders) == 1 else folders[0].parent


async def albums_by_key(session: AsyncSession, keys: Iterable[str]) -> dict[str, AlbumInLibrary]:
    """The Library albums among these album keys (`album_key`), with their tracks; a key the
    Library has no album for is left out."""
    keys = sorted(set(keys))
    if not keys:
        return {}
    albums = {
        a.key: a
        for a in (await session.execute(select(LibraryAlbum).where(LibraryAlbum.key.in_(keys))))
        .scalars()
        .all()
    }
    if not albums:
        return {}
    tracks: dict[str, list[LibraryTrack]] = defaultdict(list)
    rows = await session.execute(select(LibraryTrack).where(LibraryTrack.album_key.in_(albums)))
    for track in rows.scalars():
        tracks[track.album_key].append(track)
    return {
        key: AlbumInLibrary(
            key, _album_folder(album, tracks[key]), tracks[key], album.album, album.album_comment
        )
        for key, album in albums.items()
        if tracks[key]
    }


async def albums_by_album_artist(
    session: AsyncSession, album_artists: Iterable[str | None]
) -> dict[str, list[AlbumInLibrary]]:
    """For each of these album artists, the Library albums whose album artist
    (`album_artist_name`'s) is it, compared as the album key compares it (case and spacing
    ignored), with their tracks; a name with none is left out. One lookup for all of them."""
    wanted: dict[str, list[str]] = defaultdict(list)
    for name in {n for n in album_artists if n and n.strip()}:
        wanted[normalised(name)].append(name)
    if not wanted:
        return {}
    # Only two columns of every album: the comparison (NFKC case folding) isn't SQLite's.
    rows = await session.execute(
        select(LibraryAlbum.key, LibraryAlbum.album_artist).where(
            LibraryAlbum.album_artist.is_not(None)
        )
    )
    artist_of = {key: normalised(a) for key, a in rows if normalised(a) in wanted}
    found: dict[str, list[AlbumInLibrary]] = defaultdict(list)
    for key, album in (await albums_by_key(session, artist_of)).items():
        for name in wanted[artist_of[key]]:
            found[name].append(album)
    return dict(found)
