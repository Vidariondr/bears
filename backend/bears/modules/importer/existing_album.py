"""Existing album resolution: whether the Library already has the album a Candidate's tags put it
on, grouped like Navidrome's album PID (`bears.core.library.album_key`: the MusicBrainz Album Id,
else album artist + album), wherever that album's folder is. The layout template only decides
where Accept puts the file (`layout_tags`), not which album it joins.

Computed when a row is served rather than at match time, so it stays correct after a Library scan
or after other tracks are accepted into the album.
"""

import re
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.covers import find_folder_cover
from bears.core.library import AlbumInLibrary, album_key, albums_by_key
from bears.modules.importer.schemas import ExistingAlbumTrack, TrackCandidate

_LEADING_NUMBER = re.compile(r"^\s*(\d+)")


def layout_tags(tags: dict[str, Any], source_path: Path) -> dict[str, Any]:
    """The tag dict handed to the layout template when Accept places a track."""
    return {
        "album_artist": tags.get("album_artist") or "Unknown Artist",
        "artist": tags.get("artist") or tags.get("album_artist") or "Unknown Artist",
        "album": tags.get("album") or "Unknown Album",
        "track": tags.get("track") or 0,
        "disc": tags.get("disc") or 1,
        "year": tags.get("year") or 0,
        "title": tags.get("title") or source_path.stem,
        "ext": source_path.suffix.lstrip(".").lower(),
    }


class _AlbumTags(Protocol):
    musicbrainz_albumid: str | None
    album_artist: str | None
    artist: str | None
    album: str | None


def album_key_of(tags: _AlbumTags) -> str | None:
    """The album key a track with these tags gets in the Library; None for tags naming no album
    (no Release id and no album, or no artist at all), which never join an Existing album: the
    Library's untagged files share that empty key."""
    has_release_id = bool(tags.musicbrainz_albumid and tags.musicbrainz_albumid.strip())
    if not has_release_id and not (tags.album and (tags.album_artist or tags.artist)):
        return None
    return album_key(tags.musicbrainz_albumid, tags.album_artist, tags.artist, tags.album)


async def existing_album(session: AsyncSession, tags: _AlbumTags) -> AlbumInLibrary | None:
    """The Library album these tags would join, if there is one."""
    key = album_key_of(tags)
    if key is None:
        return None
    return (await albums_by_key(session, [key])).get(key)


def album_tracks(album: AlbumInLibrary) -> list[ExistingAlbumTrack]:
    """The album's Library tracks, ordered by disc, track number, then filename. A track without
    a title or track number tag falls back to its filename (title = stem, track = its leading
    number)."""
    tracks = []
    for row in album.tracks:
        path = Path(row.path)
        leading = _LEADING_NUMBER.match(path.stem)
        tracks.append(
            ExistingAlbumTrack(
                disc=row.disc,
                track=row.track
                if row.track is not None
                else (int(leading.group(1)) if leading else None),
                title=row.title or path.stem,
                filename=path.name,
            )
        )
    tracks.sort(key=lambda t: (t.disc or 1, t.track is None, t.track or 0, t.filename))
    return tracks


async def annotate_existing_album(session: AsyncSession, candidates: list[TrackCandidate]) -> None:
    """Set each Candidate's Existing album fields (and its album's Folder cover) in place. Never
    reorders the list."""
    keys = [album_key_of(c) for c in candidates]
    albums = await albums_by_key(session, [k for k in keys if k is not None])
    for candidate, key in zip(candidates, keys, strict=True):
        album = albums.get(key) if key is not None else None
        tracks = album_tracks(album) if album is not None else None
        candidate.fits_existing_album = tracks is not None
        candidate.existing_album_track_count = len(tracks) if tracks is not None else None
        candidate.existing_album_tracks = tracks
        candidate.track_number_taken = tracks is not None and track_number_taken(candidate, tracks)
        folder_cover = find_folder_cover(album.folder) if album is not None else None
        candidate.folder_cover = folder_cover.name if folder_cover is not None else None


def track_number_taken(candidate: TrackCandidate, tracks: list[ExistingAlbumTrack]) -> bool:
    """Whether another track in the album already has the Candidate's disc + track number. A
    missing disc number counts as disc 1 on both sides."""
    if candidate.track is None:
        return False
    disc = candidate.disc or 1
    return any(t.track == candidate.track and (t.disc or 1) == disc for t in tracks)
