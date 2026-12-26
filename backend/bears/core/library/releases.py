"""Release links and their cached tracklists.

Each album (by album key) has at most one Release link. An album whose files carry
`musicbrainz_albumid` is linked from its tags by the scan, and that link can't be overridden;
since the Release id is part of the album key, a Release id changed outside Bears makes a new
album with a fresh link and nothing cached. A link picked by hand lives only in Bears' database
and follows an album renamed outside Bears when every track of the old album now forms exactly
one new album; a split or merge drops it. Write Release to files turns a hand link into a tags
link (keeping its cached tracklist), and its Undo turns it back. An album that disappears
takes its link and tracklist with it.

The tracklist is fetched from MusicBrainz or Deezer the first time a linked album is opened (or,
for a tags link, by Getting tracklists after a scan: `bears.core.library.tracklists`), then
served from the cache until refreshed. Each album keeps its Release track count and Missing
track count, matched with `match_tracks`, so the album table can show `12/14` and filter on it.

The accessors take the caller's session (like `lookup`); the scan calls `sync_links` and
`settle_links` with its own."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library.matching import ReleaseTrack, match_tracks
from bears.core.library.models import (
    LibraryAlbum,
    LibraryProposedRelease,
    LibraryReleaseLink,
    LibraryReleaseTracklist,
    LibraryTrack,
)
from bears.core.metadata_apis import deezer, musicbrainz

SOURCES = ("musicbrainz", "deezer")
_MBID_PREFIX = "mbid:"


@dataclass(frozen=True)
class ReleaseLink:
    source: str  # "musicbrainz" | "deezer"
    release_id: str
    origin: str  # "tags" | "hand"


@dataclass(frozen=True)
class Tracklist:
    title: str | None
    date: str | None
    status: str | None  # MusicBrainz's release status ("Official"); Deezer has none
    type: str | None  # MusicBrainz's release group type, Deezer's record_type
    tracks: list[ReleaseTrack]
    # The Release's own album artist credit and its Separate artists (MusicBrainz names them);
    # a cached tracklist has neither.
    artist: str | None = None
    artists: tuple[str, ...] = ()
    # MusicBrainz's disambiguation comment ("Streaming release"), None without one; a cached
    # tracklist has none either.
    comment: str | None = None


class NoReleaseLinked(LookupError):
    pass


class TracklistUnavailable(Exception):
    """The source couldn't be reached or doesn't know the Release."""


class TagsLinked(ValueError):
    """The album's files name its Release (`musicbrainz_albumid`): its link can't be set or
    removed in Bears."""


# --- Fetching ---------------------------------------------------------------------------------


def _artist_credit(credits: list[dict] | None) -> str | None:
    if not credits:
        return None
    return "".join(f"{c.get('name', '')}{c.get('joinphrase', '')}" for c in credits) or None


def _artist_names(credits: list[dict] | None) -> tuple[str, ...]:
    return tuple(c["name"] for c in credits or [] if c.get("name"))


def _musicbrainz_tracklist(body: dict) -> Tracklist:
    tracks = []
    for medium in body.get("media") or []:
        for track in medium.get("tracks") or []:
            recording = track.get("recording") or {}
            length = track.get("length") or recording.get("length")
            isrcs = recording.get("isrcs") or []
            tracks.append(
                ReleaseTrack(
                    disc=medium.get("position") or 1,
                    position=track.get("position") or 0,
                    title=track.get("title") or recording.get("title"),
                    artist=_artist_credit(
                        track.get("artist-credit") or recording.get("artist-credit")
                    ),
                    length=length / 1000 if length else None,
                    recording_id=recording.get("id"),
                    isrc=isrcs[0] if isrcs else None,
                    release_track_id=track.get("id"),
                    artists=_artist_names(
                        track.get("artist-credit") or recording.get("artist-credit")
                    ),
                )
            )
    group = body.get("release-group") or {}
    # A compilation is an Album by primary type; Library Candidates rank it below a plain Album.
    compilation = "Compilation" in (group.get("secondary-types") or [])
    return Tracklist(
        title=body.get("title"),
        date=body.get("date") or None,
        status=body.get("status"),
        type="Compilation" if compilation else group.get("primary-type"),
        tracks=tracks,
        artist=_artist_credit(body.get("artist-credit")),
        artists=_artist_names(body.get("artist-credit")),
        comment=(body.get("disambiguation") or "").strip() or None,
    )


def _deezer_tracklist(album: dict, tracks: list[dict]) -> Tracklist:
    return Tracklist(
        title=album.get("title"),
        date=album.get("release_date") or None,
        status=None,
        type=album.get("record_type"),
        tracks=[
            ReleaseTrack(
                disc=t.get("disk_number") or 1,
                position=t.get("track_position") or 0,
                title=t.get("title"),
                artist=(t.get("artist") or {}).get("name"),
                length=float(t["duration"]) if t.get("duration") else None,
                recording_id=None,
                isrc=t.get("isrc") or None,
                release_track_id=str(t["id"]) if t.get("id") is not None else None,
            )
            for t in tracks
        ],
        artist=(album.get("artist") or {}).get("name"),
    )


async def fetch_tracklist(source: str, release_id: str) -> Tracklist:
    """The Release's tracklist from its source, uncached."""
    try:
        if source == "musicbrainz":
            return _musicbrainz_tracklist(await musicbrainz.lookup_release(release_id))
        if source == "deezer":
            album = await deezer.get_album(release_id)
            return _deezer_tracklist(album, await deezer.get_album_tracks(release_id))
    except Exception as exc:
        reason = f"{source} release {release_id}: {exc}"  # exc-text-ok: for logs only
        raise TracklistUnavailable(reason) from exc
    raise ValueError(f"unknown Release source: {source}")


# --- Reading and writing ----------------------------------------------------------------------


async def _link_row(session: AsyncSession, key: str) -> LibraryReleaseLink | None:
    return await session.scalar(
        select(LibraryReleaseLink).where(LibraryReleaseLink.album_key == key)
    )


def _as_link(row: LibraryReleaseLink) -> ReleaseLink:
    return ReleaseLink(source=row.source, release_id=row.release_id, origin=row.origin)


def _as_tracklist(row: LibraryReleaseTracklist) -> Tracklist:
    return Tracklist(
        title=row.title,
        date=row.date,
        status=row.status,
        type=row.type,
        tracks=[ReleaseTrack.from_dict(t) for t in json.loads(row.tracks)],
    )


async def release_link(session: AsyncSession, key: str) -> ReleaseLink | None:
    row = await _link_row(session, key)
    return _as_link(row) if row else None


async def release_links(session: AsyncSession, keys: Iterable[str]) -> dict[str, ReleaseLink]:
    keys = list(keys)
    links: dict[str, ReleaseLink] = {}
    for start in range(0, len(keys), 500):
        rows = await session.scalars(
            select(LibraryReleaseLink).where(
                LibraryReleaseLink.album_key.in_(keys[start : start + 500])
            )
        )
        links.update({row.album_key: _as_link(row) for row in rows})
    return links


async def cached_tracklist(session: AsyncSession, key: str) -> Tracklist | None:
    link = await _link_row(session, key)
    if link is None:
        return None
    row = await session.get(LibraryReleaseTracklist, link.id)
    return _as_tracklist(row) if row else None


async def load_tracklist(session: AsyncSession, key: str, refresh: bool = False) -> Tracklist:
    """The linked Release's tracklist: from the cache, else (or when `refresh`) fetched, cached
    and matched against the album's tracks. Commits. Raises `NoReleaseLinked` or
    `TracklistUnavailable` (the cache, if any, is kept)."""
    link = await _link_row(session, key)
    if link is None:
        raise NoReleaseLinked(key)
    row = await session.get(LibraryReleaseTracklist, link.id)
    if row is not None and not refresh:
        return _as_tracklist(row)
    source, release_id, link_id = link.source, link.release_id, link.id
    tracklist = await fetch_tracklist(source, release_id)

    # The link may have changed (a scan) while the fetch was out: cache only for the same one.
    link = await session.get(LibraryReleaseLink, link_id, populate_existing=True)
    if link is None or (link.source, link.release_id) != (source, release_id):
        return tracklist
    await _store_tracklist(session, link_id, tracklist)
    await recount(session, [link.album_key])
    await session.commit()
    return tracklist


async def _store_tracklist(session: AsyncSession, link_id: int, tracklist: Tracklist) -> None:
    row = await session.get(LibraryReleaseTracklist, link_id)
    if row is None:
        row = LibraryReleaseTracklist(link_id=link_id)
        session.add(row)
    row.title, row.date, row.status, row.type = (
        tracklist.title,
        tracklist.date,
        tracklist.status,
        tracklist.type,
    )
    row.tracks = json.dumps([asdict(t) for t in tracklist.tracks])
    row.fetched_at = datetime.now(UTC)
    await session.flush()


async def set_hand_link(
    session: AsyncSession,
    key: str,
    source: str,
    release_id: str,
    tracklist: Tracklist | None = None,
) -> None:
    """Link the album to a Release picked in Bears (replacing a hand link and its cache), caching
    `tracklist` when given (the Release's, just fetched). Commits. `TagsLinked` when the album's
    tags name its Release: the tags win."""
    if source not in SOURCES:
        raise ValueError(f"unknown Release source: {source}")
    row = await _link_row(session, key)
    if key.startswith(_MBID_PREFIX) or (row is not None and row.origin == "tags"):
        raise TagsLinked(key)
    if row is not None:
        await _drop_link(session, row)
        await session.flush()
    # Linked: what Link all proposed for it is done with.
    await session.execute(
        delete(LibraryProposedRelease).where(LibraryProposedRelease.album_key == key)
    )
    row = LibraryReleaseLink(album_key=key, source=source, release_id=release_id, origin="hand")
    session.add(row)
    await session.flush()
    if tracklist is not None:
        await _store_tracklist(session, row.id, tracklist)
    await recount(session, [key])
    await session.commit()


async def unlink(session: AsyncSession, key: str) -> bool:
    """Remove the album's hand link and its cached tracklist (its Missing tracks go with it).
    Commits. False when the album has no link; `TagsLinked` when its tags name its Release."""
    row = await _link_row(session, key)
    if row is None:
        return False
    if row.origin == "tags":
        raise TagsLinked(key)
    await _drop_link(session, row)
    await session.flush()
    await recount(session, [key])
    await session.commit()
    return True


async def _drop_link(session: AsyncSession, row: LibraryReleaseLink) -> None:
    await session.execute(
        delete(LibraryReleaseTracklist).where(LibraryReleaseTracklist.link_id == row.id)
    )
    await session.delete(row)


# --- Keeping links and counts in step with the albums -----------------------------------------


async def recount(session: AsyncSession, keys: Iterable[str]) -> None:
    """Match each album's tracks against its cached tracklist and store the counts (NULL when
    nothing is cached). A Download request for a track no longer missing is cancelled."""
    from bears.core.library.download_requests import settle_missing  # it reads tracklists

    for key in set(keys):
        album = await session.scalar(select(LibraryAlbum).where(LibraryAlbum.key == key))
        if album is None:
            await settle_missing(session, key, set())
            continue
        tracklist = await cached_tracklist(session, key)
        if tracklist is None:
            album.release_track_count = album.missing_count = None
            await settle_missing(session, key, set())
            continue
        tracks = list(
            await session.scalars(select(LibraryTrack).where(LibraryTrack.album_key == key))
        )
        result = match_tracks(tracks, tracklist.tracks)
        album.release_track_count = len(tracklist.tracks)
        album.missing_count = len(result.missing)
        await settle_missing(
            session, key, {t.release_track_id for t in result.missing if t.release_track_id}
        )


async def sync_links(session: AsyncSession, keys: Iterable[str]) -> None:
    """After these albums were rebuilt: give each album named by its tags' Release id its tags
    link (replacing any other link there), and recount the ones with a cached tracklist. Links of
    albums that no longer exist are left for `settle_links`."""
    keys = sorted(set(keys))
    existing = set(
        await session.scalars(select(LibraryAlbum.key).where(LibraryAlbum.key.in_(keys)))
    )
    for key in existing:
        if not key.startswith(_MBID_PREFIX):
            continue
        release_id = key.removeprefix(_MBID_PREFIX)
        row = await _link_row(session, key)
        wanted = ("musicbrainz", release_id, "tags")
        if row is not None and (row.source, row.release_id, row.origin) == wanted:
            continue
        if row is not None:
            await _drop_link(session, row)
            await session.flush()
        session.add(
            LibraryReleaseLink(
                album_key=key, source="musicbrainz", release_id=release_id, origin="tags"
            )
        )
    await session.flush()
    await recount(session, existing)


async def settle_links(session: AsyncSession, left: Mapping[str, set[int]]) -> None:
    """Deal with the links of albums that no longer exist, given which tracks (by id) left each
    album key in the changes just made. A hand link moves to the one album its old tracks now
    form, when that album is exactly those tracks and has no link of its own; so does a tags
    link, as a hand link, when that album's files name no Release. Every other link of a
    vanished album is deleted with its tracklist, which first goes to the new album's link when
    that links the same Release and has none cached."""
    orphans = list(
        await session.scalars(
            select(LibraryReleaseLink).where(
                ~select(LibraryAlbum.id)
                .where(LibraryAlbum.key == LibraryReleaseLink.album_key)
                .exists()
            )
        )
    )
    from bears.core.library.download_requests import move_album, settle_missing

    for link in orphans:
        target = await _renamed_to(session, left.get(link.album_key, set()))
        there = await _link_row(session, target) if target is not None else None
        if (
            target is not None
            and there is None
            and (link.origin == "hand" or not target.startswith(_MBID_PREFIX))
        ):
            # A tags link whose files no longer name the Release (Undo of Write Release to
            # files) stays as a hand link.
            await move_album(session, link.album_key, target)
            link.album_key, link.origin = target, "hand"
            await session.flush()
            await recount(session, [target])
            continue
        if there is not None and (there.source, there.release_id) == (
            link.source,
            link.release_id,
        ):
            # The same Release, now from the files' tags (Write Release to files).
            await move_album(session, link.album_key, there.album_key)
            await _keep_tracklist(session, link, there)
        else:
            await settle_missing(session, link.album_key, set())
        await _drop_link(session, link)
    await session.flush()


async def _keep_tracklist(
    session: AsyncSession, old: LibraryReleaseLink, new: LibraryReleaseLink
) -> None:
    """Hand the old link's cached tracklist to the new link of the same Release (a hand link
    written to the files) when the new one has none."""
    cached = await session.get(LibraryReleaseTracklist, old.id)
    if cached is None or await session.get(LibraryReleaseTracklist, new.id) is not None:
        return
    await _store_tracklist(session, new.id, _as_tracklist(cached))
    await recount(session, [new.album_key])


async def _renamed_to(session: AsyncSession, track_ids: set[int]) -> str | None:
    """The album key these tracks now all share, when that album has exactly these tracks."""
    if not track_ids:
        return None
    rows = list(
        await session.execute(
            select(LibraryTrack.id, LibraryTrack.album_key).where(LibraryTrack.id.in_(track_ids))
        )
    )
    keys = {key for _, key in rows}
    if len(rows) != len(track_ids) or len(keys) != 1:
        return None
    key = keys.pop()
    members = set(
        await session.scalars(select(LibraryTrack.id).where(LibraryTrack.album_key == key))
    )
    return key if members == track_ids else None
