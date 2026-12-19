"""Reading the Library for the album table: the album list (search, artist filter, flag
filters, keyset paging), one album with its tracks, and an album's cover. Read-only (Change
cover is `covers.py`)."""

import base64
import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import ColumnElement, Select, exists, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.covers import CoverImage, find_folder_cover, find_front_cover
from bears.core.library import (
    LibraryAlbum,
    LibraryReleaseLink,
    LibraryTrack,
    ReleaseLink,
    artist_names,
    load_tracklist,
    match_tracks,
    release_link,
    release_links,
)
from bears.core.library.download_requests import (
    RequestState,
    missing_request_states,
    track_request_states,
)
from bears.core.library.models import LibraryEditFile
from bears.core.library_edits import moves

FILTERS = ("missing", "scattered", "unlinked", "pending_move")


class BadCursorError(ValueError):
    pass


def _names(display: str | None, separate_json: str | None) -> list[str]:
    separate = json.loads(separate_json) if separate_json else None
    return artist_names(display, separate, settings.navidrome_artist_split)


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _relative(folder: str) -> str:
    """A folder as the user knows it: relative to the music folder when it is inside it."""
    try:
        return str(Path(folder).relative_to(settings.library_dir))
    except ValueError:
        return folder


# --- The album list ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AlbumRow:
    id: int
    album: str | None
    album_artist: str | None
    album_artist_names: list[str]
    year: int | None
    track_count: int
    scattered: bool
    pending_move: bool  # a track of it waits on a Pending move
    release_source: str | None  # the linked Release's source; None: no Release linked
    # Against the cached tracklist (None while nothing is cached): its size, and how many of its
    # tracks the album lacks.
    release_track_count: int | None
    missing_count: int | None


@dataclass(frozen=True)
class ArtistStrip:
    name: str
    albums: int
    tracks: int


@dataclass(frozen=True)
class AlbumPage:
    albums: list[AlbumRow]
    next_cursor: str | None
    total: int  # albums matching the search, artist and filters
    counts: dict[str, int]  # per filter chip: albums matching the search and artist with it on
    artist: ArtistStrip | None


def _pending_tracks() -> Select:
    return select(LibraryEditFile.track_id).where(LibraryEditFile.outcome == moves.PENDING)


def _has_pending_move() -> ColumnElement:
    return exists().where(
        LibraryTrack.album_key == LibraryAlbum.key, LibraryTrack.id.in_(_pending_tracks())
    )


async def _pending_album_keys(session: AsyncSession) -> set[str]:
    return set(
        await session.scalars(
            select(LibraryTrack.album_key).where(LibraryTrack.id.in_(_pending_tracks()))
        )
    )


def _album_row(album: LibraryAlbum, link: ReleaseLink | None, pending_keys: set[str]) -> AlbumRow:
    return AlbumRow(
        id=album.id,
        album=album.album,
        album_artist=album.album_artist,
        album_artist_names=_names(album.album_artist, None),
        year=album.year,
        track_count=album.track_count,
        scattered=album.scattered,
        pending_move=album.key in pending_keys,
        release_source=link.source if link else None,
        release_track_count=album.release_track_count,
        missing_count=album.missing_count,
    )


def _sort_key() -> tuple[ColumnElement, ...]:
    return (
        func.lower(func.coalesce(LibraryAlbum.album_artist, "")),
        func.coalesce(LibraryAlbum.year, 0),
        func.lower(func.coalesce(LibraryAlbum.album, "")),
        LibraryAlbum.id,
    )


def _encode_cursor(album: LibraryAlbum) -> str:
    values = [
        (album.album_artist or "").lower(),
        album.year or 0,
        (album.album or "").lower(),
        album.id,
    ]
    return base64.urlsafe_b64encode(json.dumps(values).encode()).decode()


def _decode_cursor(cursor: str) -> list:
    try:
        values = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        artist, year, album, album_id = values
        if not (
            isinstance(artist, str)
            and isinstance(year, int)
            and isinstance(album, str)
            and isinstance(album_id, int)
        ):
            raise ValueError
    except Exception as exc:
        raise BadCursorError("this page of albums is out of date: reload the Library") from exc
    return values


def _search(q: str) -> ColumnElement:
    pattern = _like(q)
    in_tracks = exists().where(
        LibraryTrack.album_key == LibraryAlbum.key,
        or_(
            LibraryTrack.title.ilike(pattern, escape="\\"),
            LibraryTrack.artist.ilike(pattern, escape="\\"),
            LibraryTrack.album_artist.ilike(pattern, escape="\\"),
        ),
    )
    return or_(
        LibraryAlbum.album.ilike(pattern, escape="\\"),
        LibraryAlbum.album_artist.ilike(pattern, escape="\\"),
        in_tracks,
    )


async def _artist_albums(session: AsyncSession, name: str) -> tuple[set[str], int]:
    """The album keys where `name` is the album artist or a track artist (a whole name, as
    Navidrome splits it), and how many tracks credit it either way. SQL narrows to rows that
    contain the name somewhere; the split rules decide."""
    patterns = {_like(name), _like(json.dumps(name)[1:-1])}  # JSON lists escape non-ASCII
    columns = (
        LibraryTrack.artist,
        LibraryTrack.artists,
        LibraryTrack.album_artist,
        LibraryTrack.album_artists,
    )
    rows = await session.execute(
        select(LibraryTrack.album_key, *columns).where(
            or_(*(c.like(p, escape="\\") for c in columns for p in patterns))
        )
    )
    keys: set[str] = set()
    tracks = 0
    for key, artist, artists, album_artist, album_artists in rows:
        if name in _names(artist, artists) or name in _names(album_artist, album_artists):
            keys.add(key)
            tracks += 1
    return keys, tracks


async def list_albums(
    session: AsyncSession,
    *,
    q: str = "",
    artist: str = "",
    filters: list[str] | None = None,
    cursor: str | None = None,
    limit: int = 100,
) -> AlbumPage:
    conditions: list[ColumnElement] = []
    if q.strip():
        conditions.append(_search(q.strip()))
    strip = None
    if artist:
        keys, tracks = await _artist_albums(session, artist)
        conditions.append(LibraryAlbum.key.in_(keys))
        strip = ArtistStrip(name=artist, albums=len(keys), tracks=tracks)

    flag = {
        "missing": LibraryAlbum.missing_count > 0,
        "scattered": LibraryAlbum.scattered.is_(True),
        "unlinked": ~exists().where(LibraryReleaseLink.album_key == LibraryAlbum.key),
        "pending_move": _has_pending_move(),
    }
    counts = {}
    for name in FILTERS:
        counts[name] = await session.scalar(
            select(func.count()).select_from(LibraryAlbum).where(*conditions, flag[name])
        )
    conditions += [flag[name] for name in filters or []]

    total = await session.scalar(select(func.count()).select_from(LibraryAlbum).where(*conditions))
    query = select(LibraryAlbum).where(*conditions)
    if cursor:
        query = query.where(tuple_(*_sort_key()) > tuple_(*_decode_cursor(cursor)))
    found = list(await session.scalars(query.order_by(*_sort_key()).limit(limit + 1)))
    more = len(found) > limit
    found = found[:limit]
    links = await release_links(session, [a.key for a in found])
    pending_keys = await _pending_album_keys(session)
    return AlbumPage(
        albums=[_album_row(a, links.get(a.key), pending_keys) for a in found],
        next_cursor=_encode_cursor(found[-1]) if more else None,
        total=total or 0,
        counts=counts,
        artist=strip,
    )


# --- One album --------------------------------------------------------------------------------


@dataclass(frozen=True)
class TrackRow:
    id: int
    disc: int | None
    track: int | None
    title: str | None
    artist: str | None
    artist_names: list[str]
    length: float | None
    format: str
    folder: str  # relative to the music folder
    pending_move: bool  # waiting for Navidrome to rescan before it moves
    download: RequestState | None  # its Redownload, while requested, waiting in import or failed


@dataclass(frozen=True)
class AlbumDetail(AlbumRow):
    scattered_folders: list[str] | None  # relative to the music folder; None: not Scattered
    # The first track's folder has a Folder cover, which Navidrome shows before Embedded ones.
    has_folder_cover: bool
    release: ReleaseLink | None
    tracks: list[TrackRow]


def _track_order() -> tuple[ColumnElement, ...]:
    return (
        func.coalesce(LibraryTrack.disc, 0),
        func.coalesce(LibraryTrack.track, 0),
        LibraryTrack.path,
    )


async def get_album(session: AsyncSession, album_id: int) -> AlbumDetail | None:
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return None
    tracks = list(
        await session.scalars(
            select(LibraryTrack)
            .where(LibraryTrack.album_key == album.key)
            .order_by(*_track_order())
        )
    )
    folders = json.loads(album.scattered_folders) if album.scattered_folders else None
    downloads = await track_request_states(session, [t.id for t in tracks])
    tracks = list(tracks)
    pending = set(
        await session.scalars(
            _pending_tracks().where(LibraryEditFile.track_id.in_([t.id for t in tracks]))
        )
    )
    link = await release_link(session, album.key)
    return AlbumDetail(
        **vars(_album_row(album, link, {album.key} if pending else set())),
        scattered_folders=[_relative(f) for f in folders] if folders else None,
        has_folder_cover=bool(tracks)
        and find_folder_cover(Path(tracks[0].path).parent) is not None,
        release=link,
        tracks=[
            TrackRow(
                id=t.id,
                disc=t.disc,
                track=t.track,
                title=t.title,
                artist=t.artist,
                artist_names=_names(t.artist, t.artists),
                length=t.length,
                format=t.format,
                folder=_relative(str(Path(t.path).parent)),
                pending_move=t.id in pending,
                download=downloads.get(t.id),
            )
            for t in tracks
        ],
    )


# --- The album's Release ----------------------------------------------------------------------

RELEASE_PAGES = {
    "musicbrainz": "https://musicbrainz.org/release/{}",
    "deezer": "https://www.deezer.com/album/{}",
}


@dataclass(frozen=True)
class ReleaseTrackRow:
    disc: int
    position: int
    title: str | None
    artist: str | None
    length: float | None
    track_id: int | None  # the album's track that is this one; None: a Missing track
    release_track_id: str | None
    download: RequestState | None  # a Missing track's Download request, while shown


@dataclass(frozen=True)
class AlbumRelease(ReleaseLink):
    url: str
    title: str | None
    date: str | None
    status: str | None
    type: str | None
    tracks: list[ReleaseTrackRow]
    matched: int
    total: int


async def album_release(
    session: AsyncSession, album_id: int, refresh: bool = False
) -> AlbumRelease | None:
    """The album's linked Release with its tracklist (fetched and cached the first time, or
    again when `refresh`), each release track paired with the album's track that is it. None
    when the album doesn't exist or has no Release linked; raises `TracklistUnavailable`."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return None
    link = await release_link(session, album.key)
    if link is None:
        return None
    tracklist = await load_tracklist(session, album.key, refresh=refresh)
    tracks = list(
        await session.scalars(select(LibraryTrack).where(LibraryTrack.album_key == album.key))
    )
    result = match_tracks(tracks, tracklist.tracks)
    matched = {id(release): track.id for release, track in result.matches}
    requests = await missing_request_states(session, album.key)
    return AlbumRelease(
        **vars(link),
        url=RELEASE_PAGES[link.source].format(link.release_id),
        title=tracklist.title,
        date=tracklist.date,
        status=tracklist.status,
        type=tracklist.type,
        tracks=[
            ReleaseTrackRow(
                disc=t.disc,
                position=t.position,
                title=t.title,
                artist=t.artist,
                length=t.length,
                track_id=matched.get(id(t)),
                release_track_id=t.release_track_id,
                download=None if id(t) in matched else requests.get(t.release_track_id),
            )
            for t in tracklist.tracks
        ],
        matched=len(result.matches),
        total=len(tracklist.tracks),
    )


# --- Cover ------------------------------------------------------------------------------------


async def album_cover(session: AsyncSession, album_id: int) -> Path | CoverImage | None:
    """The cover Navidrome shows for the album: its first track's Folder cover, else that
    track's Embedded cover. None when the album has neither (or doesn't exist)."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return None
    first = await session.scalar(
        select(LibraryTrack.path)
        .where(LibraryTrack.album_key == album.key)
        .order_by(*_track_order())
        .limit(1)
    )
    if first is None:
        return None
    path = Path(first)
    folder_cover = find_folder_cover(path.parent)
    if folder_cover is not None:
        return folder_cover
    try:
        return find_front_cover(path)
    except Exception:
        return None  # gone or unreadable since the last scan: no cover to show


# --- Preview playback -------------------------------------------------------------------------


async def track_audio(session: AsyncSession, track_id: int) -> Path | None:
    """The track's file, for the preview player: None when the track is unknown, its file is
    gone, or it lies outside the music folder (the path comes only from the row)."""
    track = await session.get(LibraryTrack, track_id)
    if track is None:
        return None
    path = Path(track.path).resolve()
    if not path.is_relative_to(settings.library_dir.resolve()) or not path.is_file():
        return None
    return path
