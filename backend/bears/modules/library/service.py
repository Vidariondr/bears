"""The Library for the album table: the album list (search, artist filter, flag filters,
keyset paging), one album with its tracks, its Release (and linking one by hand: a database-only
link, no file is written) and its cover (Change cover is `covers.py`)."""

import base64
import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import ColumnElement, Select, exists, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core import http
from bears.core.covers import CoverImage, find_folder_cover, find_front_cover
from bears.core.library import (
    LibraryAlbum,
    LibraryProposedRelease,
    LibraryReleaseLink,
    LibraryTrack,
    ProposedRelease,
    ReleaseLink,
    TagsLinked,
    Tracklist,
    artist_names,
    fetch_tracklist,
    load_tracklist,
    match_tracks,
    proposal,
    proposals,
    release_link,
    release_links,
    release_search,
    set_hand_link,
    unlink,
)
from bears.core.library.download_requests import (
    RequestState,
    missing_request_states,
    track_request_states,
)
from bears.core.library.models import LibraryEditFile
from bears.core.library.release_search import RELEASE_PAGES
from bears.core.library_edits import moves

FILTERS = ("missing", "scattered", "unlinked", "pending_move", "proposed")


class BadCursorError(ValueError):
    """The `cursor` of a page of albums can't be read. The message is for the user."""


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
class ProposalSummary:
    kind: str  # "confident" | "ambiguous"
    source: str | None  # the Proposed Release; None when ambiguous
    release_id: str | None
    url: str | None
    title: str | None
    date: str | None
    editions: int | None  # the Release stands for this many identical editions
    missing_count: int | None  # the Missing tracks linking it would add


def _summary(found: ProposedRelease | None) -> ProposalSummary | None:
    if found is None or found.kind == "none":
        return None
    tracklist = found.tracklist
    return ProposalSummary(
        kind=found.kind,
        source=found.source,
        release_id=found.release_id,
        url=RELEASE_PAGES[found.source].format(found.release_id) if found.source else None,
        title=tracklist.title if tracklist else None,
        date=tracklist.date if tracklist else None,
        editions=found.editions,
        missing_count=found.missing_count,
    )


@dataclass(frozen=True)
class AlbumRow:
    id: int
    album: str | None
    album_comment: str | None  # the release comment shown after its name; None: none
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
    proposal: ProposalSummary | None  # what Link all proposes for it (not linked yet)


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


def _album_row(
    album: LibraryAlbum,
    link: ReleaseLink | None,
    pending_keys: set[str],
    proposed: ProposedRelease | None,
) -> AlbumRow:
    return AlbumRow(
        id=album.id,
        album=album.album,
        album_comment=album.album_comment,
        album_artist=album.album_artist,
        album_artist_names=_names(album.album_artist, None),
        year=album.year,
        track_count=album.track_count,
        scattered=album.scattered,
        pending_move=album.key in pending_keys,
        release_source=link.source if link else None,
        release_track_count=album.release_track_count,
        missing_count=album.missing_count,
        proposal=None if link else _summary(proposed),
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
        raise BadCursorError("This page of albums is out of date. Reload the Library.") from exc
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


def track_artists(track: LibraryTrack) -> set[str]:
    """Every artist Navidrome makes of the track's artist and album artist, as `credits` reads
    them."""
    return {*_names(track.artist, track.artists), *_names(track.album_artist, track.album_artists)}


def credits(track: LibraryTrack, name: str) -> bool:
    """Whether the track credits `name` as its artist or album artist: a whole name, as
    Navidrome splits it."""
    return name in _names(track.artist, track.artists) or name in _names(
        track.album_artist, track.album_artists
    )


async def credited_tracks(session: AsyncSession, name: str) -> list[LibraryTrack]:
    """Every track crediting `name` as artist or album artist, by album. SQL narrows to rows
    that contain the name somewhere; the split rules decide."""
    patterns = {_like(name), _like(json.dumps(name)[1:-1])}  # JSON lists escape non-ASCII
    columns = (
        LibraryTrack.artist,
        LibraryTrack.artists,
        LibraryTrack.album_artist,
        LibraryTrack.album_artists,
    )
    rows = await session.scalars(
        select(LibraryTrack)
        .where(or_(*(c.like(p, escape="\\") for c in columns for p in patterns)))
        .order_by(LibraryTrack.album_key, LibraryTrack.disc, LibraryTrack.track, LibraryTrack.path)
        .execution_options(populate_existing=True)
    )
    return [track for track in rows if credits(track, name)]


async def _artist_albums(session: AsyncSession, name: str) -> tuple[set[str], int]:
    """The album keys where `name` is the album artist or a track artist, and how many tracks
    credit it either way."""
    tracks = await credited_tracks(session, name)
    return {t.album_key for t in tracks}, len(tracks)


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
        "proposed": ~exists().where(LibraryReleaseLink.album_key == LibraryAlbum.key)
        & exists().where(
            LibraryProposedRelease.album_key == LibraryAlbum.key,
            LibraryProposedRelease.kind != "none",
        ),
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
    proposed = await proposals(session, [a.key for a in found])
    return AlbumPage(
        albums=[_album_row(a, links.get(a.key), pending_keys, proposed.get(a.key)) for a in found],
        next_cursor=_encode_cursor(found[-1]) if more else None,
        total=total or 0,
        counts=counts,
        artist=strip,
    )


async def album_rows(session: AsyncSession, ids: list[int]) -> list[AlbumRow]:
    """The rows of the albums `ids`, as `list_albums` builds them, in no particular order; an id
    no album has any more is left out. For a page refreshing the rows it shows (Getting
    tracklists' counts) without loading its list again."""
    found = list(await session.scalars(select(LibraryAlbum).where(LibraryAlbum.id.in_(ids))))
    links = await release_links(session, [a.key for a in found])
    pending_keys = await _pending_album_keys(session)
    proposed = await proposals(session, [a.key for a in found])
    return [_album_row(a, links.get(a.key), pending_keys, proposed.get(a.key)) for a in found]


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
        **vars(
            _album_row(
                album, link, {album.key} if pending else set(), await proposal(session, album.key)
            )
        ),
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
class PairedRelease:
    """A Release's tracklist matched against the album's tracks."""

    source: str
    release_id: str
    url: str
    title: str | None
    date: str | None
    status: str | None
    type: str | None
    tracks: list[ReleaseTrackRow]
    matched: int
    total: int
    unmatched_track_ids: list[int]  # the album's tracks that aren't on the Release


@dataclass(frozen=True)
class AlbumRelease(PairedRelease):
    origin: str


async def _album_tracks(session: AsyncSession, key: str) -> list[LibraryTrack]:
    return list(
        await session.scalars(
            select(LibraryTrack).where(LibraryTrack.album_key == key).order_by(*_track_order())
        )
    )


def _paired(
    source: str,
    release_id: str,
    tracklist: Tracklist,
    tracks: list[LibraryTrack],
    requests: dict[str, RequestState] | None = None,  # Missing tracks' Download requests
) -> PairedRelease:
    result = match_tracks(tracks, tracklist.tracks)
    matched = {id(release): track.id for release, track in result.matches}
    requests = requests or {}
    return PairedRelease(
        source=source,
        release_id=release_id,
        url=RELEASE_PAGES[source].format(release_id),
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
        unmatched_track_ids=[t.id for t in result.unmatched],
    )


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
    tracks = await _album_tracks(session, album.key)
    requests = await missing_request_states(session, album.key)
    paired = _paired(link.source, link.release_id, tracklist, tracks, requests)
    return AlbumRelease(**vars(paired), origin=link.origin)


# --- Linking a Release by hand ----------------------------------------------------------------


async def _linkable(session: AsyncSession, album_id: int) -> LibraryAlbum | None:
    """The album, when it may be linked by hand; raises `TagsLinked` when its tags name its
    Release."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return None
    link = await release_link(session, album.key)
    if link is not None and link.origin == "tags":
        raise TagsLinked(album.key)
    return album


@dataclass(frozen=True)
class ReleaseSearch:
    artist: str
    album: str
    outcome: release_search.SearchOutcome


async def search_releases(
    session: AsyncSession, album_id: int, artist: str | None, album_name: str | None
) -> ReleaseSearch | None:
    """Find Release: MusicBrainz and Deezer searched for album artist + album (the album's own,
    unless given), ranked against its files. None when the album doesn't exist."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return None
    artist = (album.album_artist or "" if artist is None else artist).strip()
    album_name = (album.album or "" if album_name is None else album_name).strip()
    outcome = await release_search.search(artist, album_name, album.track_count, album.year)
    return ReleaseSearch(artist=artist, album=album_name, outcome=outcome)


async def preview_release(
    session: AsyncSession, album_id: int, source: str, release_id: str
) -> PairedRelease | None:
    """A Release's tracklist next to the album's tracks, before linking it: nothing is stored.
    None when the album doesn't exist; raises `TagsLinked` or `TracklistUnavailable`."""
    album = await _linkable(session, album_id)
    if album is None:
        return None
    with http.user_waiting():
        tracklist = await fetch_tracklist(source, release_id)
    return _paired(source, release_id, tracklist, await _album_tracks(session, album.key))


async def link_release(
    session: AsyncSession, album_id: int, source: str, release_id: str
) -> AlbumRelease | None:
    """Link the album to a Release by hand and cache its tracklist: no file is written. Nothing
    is linked when the tracklist can't be fetched (`TracklistUnavailable`). None when the album
    doesn't exist; raises `TagsLinked`."""
    album = await _linkable(session, album_id)
    if album is None:
        return None
    key = album.key
    with http.user_waiting():
        tracklist = await fetch_tracklist(source, release_id)
    await set_hand_link(session, key, source, release_id, tracklist)
    paired = _paired(source, release_id, tracklist, await _album_tracks(session, key))
    return AlbumRelease(**vars(paired), origin="hand")


async def unlink_release(session: AsyncSession, album_id: int) -> bool:
    """Remove the album's hand link. False when the album doesn't exist or has no link; raises
    `TagsLinked`."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return False
    return await unlink(session, album.key)


# --- Link all's proposals ---------------------------------------------------------------------


@dataclass(frozen=True)
class AlbumProposal:
    summary: ProposalSummary
    # A confident proposal's Release next to the album's tracks (from the stored tracklist).
    preview: PairedRelease | None
    results: list[release_search.ReleaseResult]  # an ambiguous album's search results


async def album_proposal(session: AsyncSession, album_id: int) -> AlbumProposal | None:
    """What Link all proposes for the album, with what review needs: no network. None when the
    album doesn't exist, is linked, or has no proposal."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None or await release_link(session, album.key) is not None:
        return None
    found = await proposal(session, album.key)
    summary = _summary(found)
    if found is None or summary is None:
        return None
    preview = None
    if found.source and found.release_id and found.tracklist:
        tracks = await _album_tracks(session, album.key)
        preview = _paired(found.source, found.release_id, found.tracklist, tracks)
    return AlbumProposal(
        summary=summary,
        preview=preview,
        results=[release_search.ReleaseResult(**r) for r in found.results],
    )


@dataclass(frozen=True)
class ProposalLinked:
    album_id: int
    release_source: str
    release_track_count: int | None
    missing_count: int | None


async def link_proposals(session: AsyncSession, album_ids: list[int]) -> list[ProposalLinked]:
    """ "Link checked": link each of these albums by hand to its confident Proposed Release,
    caching the tracklist stored with it (no network). Albums gone, already linked, or without a
    confident proposal are left out of the result."""
    linked = []
    for album_id in dict.fromkeys(album_ids):
        album = await session.get(LibraryAlbum, album_id)
        if album is None or await release_link(session, album.key) is not None:
            continue
        found = await proposal(session, album.key)
        if found is None or found.kind != "confident" or not (found.source and found.release_id):
            continue
        await set_hand_link(session, album.key, found.source, found.release_id, found.tracklist)
        await session.refresh(album)
        linked.append(
            ProposalLinked(
                album_id=album.id,
                release_source=found.source,
                release_track_count=album.release_track_count,
                missing_count=album.missing_count,
            )
        )
    return linked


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
