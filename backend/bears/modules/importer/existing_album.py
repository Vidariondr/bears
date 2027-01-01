"""Existing album resolution: whether the Library already has the album a Candidate's tags put it
on, grouped like Navidrome's album PID (`bears.core.library.album_key`: the MusicBrainz Album Id,
else album artist + album + release comment), wherever that album's folder is. The layout
template only decides where Accept puts the file (`bears.core.library_layout.layout_tags`),
not which album it joins.

Computed when a row is served rather than at match time, so it stays correct after a Library scan
or after other tracks are accepted into the album.
"""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.covers import find_folder_cover
from bears.core.library import AlbumInLibrary, album_artist_name, albums_by_key, disc_joining
from bears.core.library import album_key_of as library_album_key
from bears.modules.importer.schemas import ExistingAlbumTrack, TrackCandidate

_LEADING_NUMBER = re.compile(r"^\s*(\d+)")


class _AlbumTags(Protocol):
    musicbrainz_albumid: str | None
    album_artist: str | None
    album_artists: Sequence[str] | None
    artist: str | None
    artists: Sequence[str] | None
    album: str | None
    album_comment: str | None


def album_key_of(tags: _AlbumTags) -> str | None:
    """The album key a track with these tags gets in the Library; None for tags naming no album
    (no Release id and no album, or no artist at all), which never join an Existing album: the
    Library's untagged files share that empty key."""
    has_release_id = bool(tags.musicbrainz_albumid and tags.musicbrainz_albumid.strip())
    if not has_release_id and not (tags.album and album_artist_name(tags)):
        return None
    return library_album_key(tags)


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


class _PlacedTags(_AlbumTags, Protocol):
    title: str | None
    track: int | None
    disc: int | None


async def annotate_existing_album(
    session: AsyncSession, candidates: list[TrackCandidate], final: Sequence[_PlacedTags]
) -> None:
    """Set each Candidate's Existing album fields (and its album's Folder cover) in place, by
    `final`: per Candidate, the tags the file would hold after Accepting it (issue 38: a value
    kept from the file counts). Never reorders the list."""
    keys = [album_key_of(tags) for tags in final]
    albums = await albums_by_key(session, [k for k in keys if k is not None])
    for candidate, tags, key in zip(candidates, final, keys, strict=True):
        album = albums.get(key) if key is not None else None
        tracks = album_tracks(album) if album is not None else None
        candidate.fits_existing_album = tracks is not None
        candidate.existing_album_track_count = len(tracks) if tracks is not None else None
        candidate.existing_album_tracks = tracks
        candidate.existing_album_comment = album.album_comment if album is not None else None
        candidate.track_number_taken = tracks is not None and track_number_taken(tags, tracks)
        folder_cover = find_folder_cover(album.folder) if album is not None else None
        candidate.folder_cover = folder_cover.name if folder_cover is not None else None


def track_number_taken(tags: _PlacedTags, tracks: list[ExistingAlbumTrack]) -> bool:
    """Whether another track in the album already has these tags' disc + track number. A
    missing disc number counts as disc 1 on both sides."""
    if tags.track is None:
        return False
    disc = tags.disc or 1
    return any(t.track == tags.track and (t.disc or 1) == disc for t in tracks)


async def join_album_discs(
    session: AsyncSession,
    candidates: list[TrackCandidate],
    final: Sequence[_PlacedTags],
    untitled: str,
) -> None:
    """Give each Candidate that joins a Library album the disc it takes there (issue 39, Move to
    album's rule: `disc_joining`), in place, by `final` (per Candidate, the tags Accept would
    leave in the file; `untitled` names a track without a title). Left as it is: a disc a
    Release track gave, i.e. a Library Candidate's tracklist position, and a Replacement, which
    keeps the Library track's. On the very Release the album is keyed by (its MusicBrainz Album
    Id), a disc the album has no track on yet is another disc of it, also left; only a blank
    and disc 1 are made to agree."""
    keys = [album_key_of(tags) for tags in final]
    albums = await albums_by_key(session, [k for k in keys if k is not None])
    for candidate, tags, key in zip(candidates, final, keys, strict=True):
        album = albums.get(key) if key is not None else None
        if album is None or _placed_by_a_release(candidate):
            continue
        on_the_release = candidate.library_fit is None and bool(
            tags.musicbrainz_albumid and tags.musicbrainz_albumid.strip()
        )
        if on_the_release and (tags.disc or 1) not in {t.disc or 1 for t in album.tracks}:
            continue
        joined = disc_joining(
            (t.disc for t in album.tracks),
            tags.disc,
            title=tags.title or untitled,
            album=album.album or "this album",
        )
        candidate.disc = joined.disc
        candidate.disc_cleared = joined.disc is None
        candidate.disc_warning = joined.warning


def _placed_by_a_release(candidate: TrackCandidate) -> bool:
    fit = candidate.library_fit
    return candidate.replacement is not None or (fit is not None and fit.kind != "joins")
