"""The album panel of an Incoming album (`.scratch/album-review/spec.md`, "Matching"): its album
Candidates and the chosen Release's tracklist with each member placed on its track.

Computed each time it is served, like Library Candidates, so a member that finishes matching,
joins or leaves shows at once. Only the user's choice is stored (`chosen_release` in the
album's state). Album Candidates, best first:

1. the Releases the members' own Candidates name (a MusicBrainz album id, a Deezer album),
   ranked by how many members name each, then earliest year;
2. a MusicBrainz + Deezer search (`bears.core.library.release_search`) for the members' most
   common album artist + album;
3. the Library albums the members fit by their cached tracklists (`bears.core.library.fits`).

Without a choice the top one is chosen. Its tracklist comes from its source
(`fetch_tracklist`, kept in memory a while) or, for a Library album, from the cache; each
member is placed by `match_tracks`, fed the member's Candidate on that Release when it has
one (its release track and recording ids), else its best Candidate's recording id and ISRC
with the file's own title, disc and track. A member that is a track already taken by another
(`same_track`) is placed there too, so both are flagged."""

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.library import (
    Recording,
    ReleaseTrack,
    Tracklist,
    TracklistUnavailable,
    cached_tracklist,
    fetch_tracklist,
    fits,
    match_tracks,
    release_search,
)
from bears.core.library.matching import same_track
from bears.core.library_layout import UnusableLayoutError
from bears.core.metadata_apis import coverartarchive
from bears.core.tags import TrackTags, UnsupportedTagFormatError, open_audio, tags_of
from bears.core.tallies import most_common_filled
from bears.modules.importer import album_cover, album_state, album_tags, service
from bears.modules.importer.library_candidates import album_fields
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.schemas import (
    AlbumAcceptOut,
    AlbumCandidate,
    AlbumMemberOut,
    AlbumReleaseSearchOut,
    AlbumTagEdits,
    AlbumTrackOut,
    HandAlbumFields,
    HandTags,
    IncomingAlbumDetail,
    TrackCandidate,
)
from bears.modules.importer.status import TERMINAL_STATUSES, IncomingStatus

SOURCES = ("musicbrainz", "deezer", "library")
LIBRARY = "library"

_TRACKLIST_TTL = 3600.0  # seconds a fetched tracklist is reused
_SEARCH_TTL = 600.0
_CACHE_LIMIT = 64
_tracklists: dict[tuple[str, str], tuple[float, Tracklist]] = {}
_searches: dict[tuple[str, str, int, int | None], tuple[float, release_search.SearchOutcome]] = {}


class AlbumGone(LookupError):
    """No such Incoming album, or it has fewer than two members in flight."""


def forget_cached() -> None:
    """Drop the fetched tracklists and searches kept in memory (tests start from none)."""
    _tracklists.clear()
    _searches.clear()


def _remember[K, V](cache: dict[K, tuple[float, V]], key: K, value: V) -> V:
    if len(cache) >= _CACHE_LIMIT:
        cache.pop(min(cache, key=lambda k: cache[k][0]))
    cache[key] = (time.monotonic(), value)
    return value


def _recalled[K, V](cache: dict[K, tuple[float, V]], key: K, ttl: float) -> V | None:
    kept = cache.get(key)
    if kept is None or time.monotonic() - kept[0] > ttl:
        return None
    return kept[1]


async def _fetched_tracklist(source: str, release_id: str) -> Tracklist:
    key = (source, release_id)
    kept = _recalled(_tracklists, key, _TRACKLIST_TTL)
    if kept is not None:
        return kept
    return _remember(_tracklists, key, await fetch_tracklist(source, release_id))


# --- Members ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Member:
    row: PendingImport
    tags: TrackTags
    length: float | None
    candidates: list[TrackCandidate]

    @property
    def id(self) -> str:
        return self.row.id

    @property
    def best(self) -> TrackCandidate | None:
        return self.candidates[0] if self.candidates else None


def _read(path: Path) -> tuple[TrackTags, float | None]:
    try:
        audio = open_audio(path)
    except (UnsupportedTagFormatError, OSError):
        return TrackTags(), None
    return tags_of(audio), getattr(getattr(audio, "info", None), "length", None)


async def _members(session: AsyncSession, album_id: str) -> tuple[IncomingAlbum, list[_Member]]:
    album = await session.get(IncomingAlbum, album_id)
    if album is None:
        raise AlbumGone(album_id)
    rows = list(
        (
            await session.execute(
                select(PendingImport)
                .where(
                    PendingImport.incoming_album_id == album_id,
                    PendingImport.status.notin_(TERMINAL_STATUSES),
                )
                .order_by(PendingImport.source_path)
            )
        ).scalars()
    )
    if not album.shown_with(len(rows)):
        raise AlbumGone(album_id)
    read = await asyncio.gather(*(asyncio.to_thread(_read, Path(r.source_path)) for r in rows))
    return album, [
        _Member(
            row=row,
            tags=tags,
            length=length,
            candidates=[TrackCandidate.model_validate(c) for c in _json_list(row.candidates_json)],
        )
        for row, (tags, length) in zip(rows, read, strict=True)
    ]


def _json_list(text: str | None) -> list[dict[str, Any]]:
    return json.loads(text) if text else []


# --- Album Candidates -------------------------------------------------------------------------


def _candidate_id(source: str, release_id: str) -> str:
    return f"{source}:{release_id}"


def _release_of(candidate: TrackCandidate) -> tuple[str, str] | None:
    """The Release a member's Candidate names, as (source, release id)."""
    if candidate.musicbrainz_albumid and candidate.source != LIBRARY:
        return "musicbrainz", candidate.musicbrainz_albumid
    if candidate.deezer_album_id:
        return "deezer", candidate.deezer_album_id
    return None


def _named_releases(members: list[_Member]) -> list[AlbumCandidate]:
    """The Releases the members' own Candidates name, most members first, then earliest."""
    found: dict[str, tuple[AlbumCandidate, set[str], int | None]] = {}
    for member in members:
        for candidate in member.candidates:
            release = _release_of(candidate)
            if release is None:
                continue
            source, release_id = release
            key = _candidate_id(source, release_id)
            if key not in found:
                album = AlbumCandidate(
                    id=key,
                    source=source,
                    release_id=release_id,
                    origin="candidates",
                    album=candidate.album,
                    album_artist=candidate.album_artist,
                    album_artists=candidate.album_artists,
                    date=str(candidate.year) if candidate.year else None,
                    # A MusicBrainz Candidate's type is None for a plain Album.
                    type=candidate.release_type or ("Album" if source == "musicbrainz" else None),
                    cover_url=candidate.cover_url,
                    url=release_search.RELEASE_PAGES[source].format(release_id),
                )
                found[key] = (album, set(), candidate.year)
            found[key][1].add(member.id)
    ranked = sorted(found.values(), key=lambda f: (-len(f[1]), f[2] is None, f[2] or 0))
    return [album.model_copy(update={"held": len(held)}) for album, held, _ in ranked]


def _shared_album(members: list[_Member]) -> tuple[str, str, int | None]:
    """The members' mostly shared album artist, album and year: their own tags, else their best
    Candidates'."""

    def pick(field: str, fallback: str | None = None) -> Any:
        own = most_common_filled(
            getattr(m.tags, field) or (getattr(m.tags, fallback) if fallback else None)
            for m in members
        )
        if own is not None:
            return own
        return most_common_filled(
            getattr(m.best, field) or (getattr(m.best, fallback) if fallback else None)
            for m in members
            if m.best is not None
        )

    return pick("album_artist", "artist") or "", pick("album") or "", pick("year")


def _from_search(result: release_search.ReleaseResult, origin: str) -> AlbumCandidate:
    cover = result.cover_url
    if cover is None and result.source == "musicbrainz":
        cover = coverartarchive.front_cover_url(result.release_id)
    return AlbumCandidate(
        id=_candidate_id(result.source, result.release_id),
        source=result.source,
        release_id=result.release_id,
        origin=origin,  # type: ignore[arg-type]
        album=result.title,
        album_artist=result.artist,
        date=result.date,
        type=result.type,
        country=result.country,
        format=result.format,
        track_count=result.track_count,
        cover_url=cover,
        url=result.url,
    )


async def _searched(members: list[_Member]) -> release_search.SearchOutcome:
    artist, album, year = _shared_album(members)
    key = (artist, album, len(members), year)
    kept = _recalled(_searches, key, _SEARCH_TTL)
    if kept is not None:
        return kept
    outcome = await release_search.search(artist, album, len(members), year)
    if outcome.failed:
        return outcome  # asked again next time
    return _remember(_searches, key, outcome)


def _merge_search(
    named: list[AlbumCandidate], outcome: release_search.SearchOutcome
) -> list[AlbumCandidate]:
    """The named Releases, filled in with what the search knows of them, then the search's
    other Releases."""
    by_id = {c.id: i for i, c in enumerate(named)}
    merged = list(named)
    for result in outcome.results:
        found = _from_search(result, "search")
        if found.id in by_id:
            i = by_id[found.id]
            known = merged[i].model_dump(exclude_none=True)
            merged[i] = found.model_copy(update=known)
        else:
            by_id[found.id] = len(merged)
            merged.append(found)
    return merged


@dataclass(frozen=True)
class _LibraryAlbum:
    candidate: AlbumCandidate
    release: tuple[str, str]  # the link's source and Release id
    tracklist: Tracklist


async def _library_albums(session: AsyncSession, members: list[_Member]) -> list[_LibraryAlbum]:
    """The Library albums the members fit by their cached tracklists, most members first."""
    held: dict[str, set[str]] = {}
    first: dict[str, Any] = {}
    for member in members:
        best = member.best
        recording = Recording(
            title=(best.title if best else None) or member.tags.title,
            length=member.length,
            recording_id=(best.musicbrainz_trackid if best else None)
            or member.tags.musicbrainz_trackid,
            isrc=member.tags.isrc or (best.isrc if best else None),
        )
        for fit in await fits(session, [recording]):
            held.setdefault(fit.album.key, set()).add(member.id)
            first.setdefault(fit.album.key, fit)
    made = []
    for key, fit in first.items():
        fields = album_fields(fit.album.tracks)
        made.append(
            _LibraryAlbum(
                candidate=AlbumCandidate(
                    id=_candidate_id(LIBRARY, key),
                    source=LIBRARY,
                    release_id=key,
                    origin="library",
                    album=fields["album"],
                    album_artist=fields["album_artist"],
                    album_artists=fields["album_artists"],
                    date=fit.tracklist.date or (str(fields["year"]) if fields["year"] else None),
                    type=fit.tracklist.type,
                    track_count=len(fit.tracklist.tracks),
                    held=len(held[key]),
                ),
                release=(fit.link.source, fit.link.release_id),
                tracklist=fit.tracklist,
            )
        )
    made.sort(key=lambda a: -(a.candidate.held or 0))
    return made


# --- Placing members --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Placeable:
    """A member as `match_tracks` reads it, for one Release."""

    member_id: str
    title: str | None
    disc: int | None
    track: int | None
    length: float | None
    musicbrainz_releasetrackid: str | None
    musicbrainz_trackid: str | None
    isrc: str | None


def _placeable(member: _Member, release: tuple[str, str] | None) -> _Placeable:
    on_it = next((c for c in member.candidates if release and _release_of(c) == release), None)
    best = member.best
    if on_it is not None:
        return _Placeable(
            member_id=member.id,
            title=on_it.title or member.tags.title,
            disc=on_it.disc or member.tags.disc,
            track=on_it.track or member.tags.track,
            length=member.length,
            musicbrainz_releasetrackid=on_it.musicbrainz_releasetrackid,
            musicbrainz_trackid=on_it.musicbrainz_trackid or member.tags.musicbrainz_trackid,
            isrc=member.tags.isrc or on_it.isrc,
        )
    return _Placeable(
        member_id=member.id,
        title=member.tags.title or (best.title if best else None),
        disc=member.tags.disc or (best.disc if best else None),
        track=member.tags.track or (best.track if best else None),
        length=member.length,
        musicbrainz_releasetrackid=member.tags.musicbrainz_releasetrackid,
        musicbrainz_trackid=member.tags.musicbrainz_trackid
        or (best.musicbrainz_trackid if best else None),
        isrc=member.tags.isrc or (best.isrc if best else None),
    )


def place(
    members: list[_Placeable], tracks: list[ReleaseTrack]
) -> tuple[list[list[str]], list[str]]:
    """Each release track's member ids (in tracklist order) and the ids on no track. A member
    that is a track another member already holds goes there too: two on one track."""
    matched = match_tracks(members, tracks)
    on_track: dict[int, list[str]] = {i: [] for i in range(len(tracks))}
    index = {id(t): i for i, t in enumerate(tracks)}
    for release, member in matched.matches:
        on_track[index[id(release)]].append(member.member_id)
    held = [index[id(release)] for release, _ in matched.matches]
    unplaced = []
    for member in matched.unmatched:
        twin = next((i for i in held if same_track(member, tracks[i])), None)
        if twin is None:
            unplaced.append(member.member_id)
        else:
            on_track[twin].append(member.member_id)
    return [on_track[i] for i in range(len(tracks))], unplaced


def track_key(track: ReleaseTrack) -> str:
    """How a placement names a Release track: "<disc>-<position>"."""
    return f"{track.disc}-{track.position}"


def with_placements(
    placed: list[list[str]],
    unplaced: list[str],
    tracks: list[ReleaseTrack],
    placements: dict[str, str | None],
    member_ids: list[str],
) -> tuple[list[list[str]], list[str]]:
    """`place`'s result with the user's own placements over it (state `placements`: member id →
    `track_key`, or None for Not on this Release). Members without one stay where `place` put
    them; placements of members no longer in the album are ignored."""
    keys = [track_key(t) for t in tracks]
    mine = {m: placements[m] for m in member_ids if m in placements}
    placed = [[m for m in ids if m not in mine] for ids in placed]
    unplaced = [m for m in unplaced if m not in mine]
    for member_id, key in mine.items():
        if key in keys:
            placed[keys.index(key)].append(member_id)
        else:
            unplaced.append(member_id)
    return placed, unplaced


# --- The panel --------------------------------------------------------------------------------


def _relative(folder: str | None) -> str | None:
    if folder is None:
        return None
    path = Path(folder)
    if path.is_relative_to(settings.import_dir):
        return path.relative_to(settings.import_dir).as_posix()
    return path.as_posix()


def tracklist_failure(source: str) -> str:
    """A tracklist that couldn't be fetched, for the user."""
    name = release_search.SOURCE_NAMES.get(source, "your Library")
    return f"Couldn't get this Release's tracks from {name}. Choose another, or try again later."


@dataclass
class Review:
    """An Incoming album as the panel and Accept album see it: the album Candidates, the chosen
    one, its tracklist (None when nothing is chosen or it couldn't be fetched) and where each
    member sits on it (the user's placements over `place`'s)."""

    album: IncomingAlbum
    members: list[_Member]
    candidates: list[AlbumCandidate]
    chosen: AlbumCandidate | None
    search_failed: list[str]
    tracklist: Tracklist | None = None
    release: tuple[str, str] | None = None  # (source, release id) the tracklist is of
    placed: list[list[str]] = field(default_factory=list)  # member ids per tracklist track
    unplaced: list[str] = field(default_factory=list)
    tracklist_error: str | None = None
    edits: AlbumTagEdits = field(default_factory=AlbumTagEdits)  # state `tag_edits`
    hand: HandTags | None = None  # state `tag_by_hand`, a row per member; None: a Release

    @property
    def matching(self) -> int:
        return sum(m.row.status == IncomingStatus.SCANNING for m in self.members)

    @property
    def name(self) -> str | None:
        """The album's name: Tag by hand's, the edited or the chosen Release's, else the
        members' mostly shared one."""
        return (
            (self.hand.album.album if self.hand else None)
            or self.edits.album.album
            or (self.chosen.album if self.chosen else None)
            or _shared_album(self.members)[1]
            or None
        )

    def track_of(self, member_id: str) -> ReleaseTrack | None:
        if self.tracklist is None:
            return None
        for track, ids in zip(self.tracklist.tracks, self.placed, strict=True):
            if member_id in ids:
                return track
        return None

    def blockers(self) -> list[str]:
        """What holds Accept album back, for the user; empty when it can go."""
        held: list[str] = []
        if self.hand is not None:
            if self.matching:
                held.append(_count(self.matching, "file", "still matching"))
            return held + album_tags.hand_blockers(self.hand)
        if self.tracklist is None:
            held.append(
                "No tracks for this Release" if self.tracklist_error else "No Release chosen"
            )
        if self.matching:
            held.append(_count(self.matching, "file", "still matching"))
        if self.tracklist is not None and self.unplaced:
            held.append(_count(len(self.unplaced), "file", "not on a track"))
        clashes = sum(len(ids) > 1 for ids in self.placed)
        if clashes:
            held.append(_count(clashes, "track", "with two files"))
        return held


def _count(n: int, noun: str, rest: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'} {rest}"


async def review(session: AsyncSession, album_id: str) -> Review:
    """Everything the panel shows, worked out now. Raises `AlbumGone`."""
    album, members = await _members(session, album_id)
    candidates = _named_releases(members)
    outcome = await _searched(members)
    candidates = _merge_search(candidates, outcome)
    library = await _library_albums(session, members)
    candidates += [a.candidate for a in library]

    chosen_state = album.state.get("chosen_release")
    chosen = AlbumCandidate.model_validate(chosen_state) if chosen_state else None
    if chosen is not None:
        listed = next((c for c in candidates if c.id == chosen.id), None)
        if listed is None:
            candidates.insert(0, chosen)
        else:
            chosen = listed
    elif candidates:
        chosen = candidates[0]

    hand = album_tags.tag_by_hand(album.state)
    if hand is not None:
        found = Review(album, members, candidates, None, outcome.failed)
        found.hand = album_tags.with_rows_for(hand, _hand_files(members))
        return found
    found = Review(album, members, candidates, chosen, outcome.failed)
    found.edits = album_tags.tag_edits(album.state)
    if chosen is None:
        return found
    try:
        tracklist, release = await _chosen_tracklist(session, chosen, library)
    except TracklistUnavailable:
        found.tracklist_error = tracklist_failure(chosen.source)
        return found
    placed, unplaced = place([_placeable(m, release) for m in members], tracklist.tracks)
    placed, unplaced = with_placements(
        placed,
        unplaced,
        tracklist.tracks,
        album.state.get("placements", {}),
        [m.id for m in members],
    )
    filled = _filled_in(chosen, tracklist, len(members) - len(unplaced))
    found.candidates = [filled if c.id == chosen.id else c for c in candidates]
    found.chosen = filled
    found.tracklist, found.release = tracklist, release
    found.placed, found.unplaced = placed, unplaced
    return found


_RELEASE_ID_FIELDS = ("musicbrainz_albumid", "musicbrainz_releasetrackid")


def release_tags(found: Review, track: ReleaseTrack) -> TrackTags:
    """What Accept album writes to the file on `track`: the Release's album-wide tags plus the
    track's own title, artist, Separate artists, disc and number (and, from MusicBrainz, its
    album, release track and recording ids, its comment and its number of discs), with the
    user's Edit tags over them (the ids stay)."""
    chosen = found.chosen
    assert chosen is not None and found.tracklist is not None and found.release is not None
    source, release_id = found.release
    date = chosen.date or found.tracklist.date
    album = album_tags.edited_album(
        {
            "album": chosen.album or found.tracklist.title,
            "album_artist": chosen.album_artist or found.tracklist.artist,
            "album_artists": chosen.album_artists or list(found.tracklist.artists),
            "year": date[:4] if date else None,
        },
        found.edits,
    )
    own = album_tags.edited_track(
        {
            "title": track.title,
            "artist": track.artist or album["album_artist"],
            "artists": list(track.artists),
        },
        found.edits,
        track_key(track),
    )
    # A Deezer Release's track ids are Deezer's: MusicBrainz fields only hold MusicBrainz ids
    # (the file's own are cleared, `cleared_fields`, as single-track Accept does).
    musicbrainz = source == "musicbrainz"
    discs = {t.disc for t in found.tracklist.tracks}
    return TrackTags.from_mapping(
        {
            **album,
            **own,
            "disc": track.disc,
            "disc_total": len(discs),
            "album_comment": found.tracklist.comment if musicbrainz else None,
            "track": track.position,
            "musicbrainz_albumid": release_id if musicbrainz else None,
            "musicbrainz_releasetrackid": track.release_track_id if musicbrainz else None,
            "musicbrainz_trackid": track.recording_id if musicbrainz else None,
        }
    )


def _hand_files(members: list[_Member]) -> list[album_tags.HandFile]:
    return [album_tags.HandFile(m.id, Path(m.row.source_path), m.tags, m.best) for m in members]


def planned_tags(found: Review) -> list[tuple[str, TrackTags]]:
    """Each member Accept album puts in, in order, with the tags it writes: Tag by hand's rows,
    else the members on the chosen Release's tracks (`release_tags`)."""
    if found.hand is not None:
        return [(row.member_id, album_tags.hand_tags(found.hand, row)) for row in found.hand.rows]
    if found.tracklist is None or found.chosen is None:
        return []
    return [
        (member_id, release_tags(found, track))
        for track, ids in zip(found.tracklist.tracks, found.placed, strict=True)
        for member_id in ids
    ]


def member_tags(found: Review, member_id: str) -> TrackTags | None:
    """What Accept album writes to one member; None while it's on no track."""
    return dict(planned_tags(found)).get(member_id)


def cleared_fields(found: Review) -> tuple[str, ...]:
    """The Release ids Accept album removes from each file: all of them unless the Release is a
    MusicBrainz one (a file's own would put it on another Navidrome album); Tag by hand writes
    no MusicBrainz ids, so it also removes the recording id. A MusicBrainz Release without a
    comment removes the file's own (it would name another edition, and Navidrome's album PID
    falls back to it)."""
    if found.hand is not None:
        return (*_RELEASE_ID_FIELDS, "musicbrainz_trackid")
    if found.release is not None and found.release[0] == "musicbrainz":
        return ("album_comment",)
    return _RELEASE_ID_FIELDS


async def target_folder(session: AsyncSession, found: Review) -> Path | None:
    """The library album folder Accept album puts the files in (the first placed member's);
    None while no member is on a track or the layout can't place it."""
    if found.tracklist is None:
        return None
    for track, ids in zip(found.tracklist.tracks, found.placed, strict=True):
        if not ids:
            continue
        row = next(m.row for m in found.members if m.id == ids[0])
        try:
            path = await service.library_path_for(
                session, release_tags(found, track), Path(row.source_path)
            )
        except UnusableLayoutError:
            return None
        return path.parent
    return None


def _shown_tags(tags: TrackTags) -> dict[str, Any]:
    return {"title": tags.title, "artist": tags.artist, "album": tags.album, "track": tags.track}


def _accept_out(album: IncomingAlbum) -> AlbumAcceptOut | None:
    accept = album_state.AcceptState.of(album)
    if accept is None:
        return None
    return AlbumAcceptOut.model_validate(accept.model_dump())


async def album_detail(session: AsyncSession, album_id: str) -> IncomingAlbumDetail:
    """The album panel. Raises `AlbumGone`."""
    found = await review(session, album_id)
    members, chosen = found.members, found.chosen
    tracks: list[AlbumTrackOut] | None = None
    if found.tracklist is not None:
        tracks = [
            AlbumTrackOut(
                disc=t.disc,
                position=t.position,
                title=t.title,
                artist=t.artist,
                artists=list(t.artists),
                length=t.length,
                member_ids=ids,
            )
            for t, ids in zip(found.tracklist.tracks, found.placed, strict=True)
        ]

    planned = dict(planned_tags(found))

    def will_be(member: _Member) -> dict[str, Any] | None:
        tags = planned.get(member.id)
        return _shown_tags(tags) if tags is not None else None

    # The album as Accept album writes it: Tag by hand's, else the Release's with Edit tags.
    artist, name, _ = _shared_album(members)
    if found.hand is not None:
        named = {
            "album": found.hand.album.album or name or None,
            "album_artist": found.hand.album.album_artist or None,
            "album_artists": [],
        }
    else:
        named = album_tags.edited_album(
            {
                "album": (chosen.album if chosen else None) or name or None,
                "album_artist": (chosen.album_artist if chosen else None) or artist or None,
                "album_artists": chosen.album_artists if chosen else [],
            },
            found.edits,
        )
    return IncomingAlbumDetail(
        id=found.album.id,
        folder=_relative(found.album.folder),
        members=[
            AlbumMemberOut(
                id=m.id,
                file_name=Path(m.row.source_path).name,
                path=_relative(m.row.source_path) or m.row.source_path,
                format=Path(m.row.source_path).suffix.lstrip(".").upper(),
                length=m.length,
                status=m.row.status,
                error=m.row.error,
                file_tags=_shown_tags(m.tags),
                will_be=will_be(m),
            )
            for m in members
        ],
        total=len(members),
        matching=found.matching,
        album=named["album"] or None,
        album_artist=named["album_artist"] or None,
        album_artists=named["album_artists"] or [],
        candidates=found.candidates,
        chosen_id=chosen.id if chosen else None,
        tracks=tracks,
        not_on_release=found.unplaced if tracks is not None else [],
        tracklist_error=found.tracklist_error,
        search_failed=found.search_failed,
        blockers=found.blockers(),
        accept=_accept_out(found.album),
        tag_edits=found.edits,
        tag_by_hand=found.hand,
        cover=album_cover.cover_out(
            found, await album_cover.file_mode(session), await target_folder(session, found)
        ),
    )


def _filled_in(chosen: AlbumCandidate, tracklist: Tracklist, held: int) -> AlbumCandidate:
    """The chosen album Candidate with what its tracklist says, and how many members it holds."""
    return chosen.model_copy(
        update={
            "album": chosen.album or tracklist.title,
            "album_artist": chosen.album_artist or tracklist.artist,
            "album_artists": chosen.album_artists or list(tracklist.artists),
            "date": tracklist.date or chosen.date,
            "type": chosen.type or tracklist.type,
            "track_count": len(tracklist.tracks),
            "held": held,
        }
    )


async def _chosen_tracklist(
    session: AsyncSession, chosen: AlbumCandidate, library: list[_LibraryAlbum]
) -> tuple[Tracklist, tuple[str, str]]:
    if chosen.source == LIBRARY:
        known = next((a for a in library if a.candidate.id == chosen.id), None)
        if known is not None:
            return known.tracklist, known.release
        cached = await cached_tracklist(session, chosen.release_id)
        if cached is None:
            raise TracklistUnavailable(f"library album {chosen.release_id}: not linked")
        return cached, (LIBRARY, chosen.release_id)
    return await _fetched_tracklist(chosen.source, chosen.release_id), (
        chosen.source,
        chosen.release_id,
    )


async def choose_release(
    session: AsyncSession, album_id: str, candidate: AlbumCandidate
) -> IncomingAlbumDetail:
    """Make `candidate` the chosen Release. Raises `AlbumGone`, `AlbumActionRefused` (while
    Accept album runs, as every change to the album below)."""
    album, _ = await _members(session, album_id)
    album_state.refuse_while_accepting(album)
    # The user's placements and edits were of the other Release's tracks.
    album.set_state(
        chosen_release=candidate.model_dump(exclude={"held"}),
        placements=None,
        tag_edits=None,
        tag_by_hand=None,
    )
    await album_state.commit(session)
    return await album_detail(session, album_id)


async def edit_tags(
    session: AsyncSession, album_id: str, edits: AlbumTagEdits
) -> IncomingAlbumDetail:
    """Store Edit tags (all of them: what isn't in `edits` is no longer edited). Raises
    `AlbumGone`, `AlbumActionRefused`."""
    album, _ = await _members(session, album_id)
    album_state.refuse_while_accepting(album)
    stored = edits.model_dump(exclude_none=True)
    stored["tracks"] = {key: track for key, track in stored["tracks"].items() if track}
    album.set_state(tag_edits=stored if stored["album"] or stored["tracks"] else None)
    await album_state.commit(session)
    return await album_detail(session, album_id)


async def start_tag_by_hand(session: AsyncSession, album_id: str) -> IncomingAlbumDetail:
    """Tag by hand: drop the Release (and its edits) for a form prefilled from the files.
    Raises `AlbumGone`, `AlbumActionRefused`."""
    album, members = await _members(session, album_id)
    album_state.refuse_while_accepting(album)
    artist, name, year = _shared_album(members)
    genre = most_common_filled(m.tags.genre[0] for m in members if m.tags.genre)
    hand = HandTags(
        album=HandAlbumFields(
            album=name or None,
            album_artist=artist or None,
            year=year,
            genre=[genre] if genre else [],
        ),
        rows=album_tags.prefilled_rows(_hand_files(members)),
    )
    album.set_state(tag_by_hand=hand.model_dump(), tag_edits=None)
    await album_state.commit(session)
    return await album_detail(session, album_id)


async def save_tag_by_hand(
    session: AsyncSession, album_id: str, hand: HandTags
) -> IncomingAlbumDetail:
    """Store Tag by hand's form. Raises `AlbumGone`, `AlbumActionRefused`."""
    album, members = await _members(session, album_id)
    album_state.refuse_while_accepting(album)
    album.set_state(tag_by_hand=album_tags.with_rows_for(hand, _hand_files(members)).model_dump())
    await album_state.commit(session)
    return await album_detail(session, album_id)


async def search_releases(
    session: AsyncSession, album_id: str, query: str
) -> AlbumReleaseSearchOut:
    """The search box: a pasted MusicBrainz or Deezer link is that Release; "Artist - Album"
    searches both; anything else is searched as an album name. Raises `AlbumGone`."""
    _, members = await _members(session, album_id)
    ref = release_search.parse_release_ref(query)
    if ref is not None:
        source, release_id = ref
        try:
            tracklist = await _fetched_tracklist(source, release_id)
        except TracklistUnavailable:
            return AlbumReleaseSearchOut(results=[], failed=[tracklist_failure(source)])
        found = AlbumCandidate(
            id=_candidate_id(source, release_id),
            source=source,
            release_id=release_id,
            origin="manual",
            url=release_search.RELEASE_PAGES[source].format(release_id),
            cover_url=coverartarchive.front_cover_url(release_id)
            if source == "musicbrainz"
            else None,
        )
        return AlbumReleaseSearchOut(results=[_filled_in(found, tracklist, 0)], failed=[])
    artist, _, album = query.partition(" - ")
    if not album:
        artist, album = "", query
    outcome = await release_search.search(artist.strip(), album.strip(), len(members), None)
    return AlbumReleaseSearchOut(
        results=[_from_search(r, "manual") for r in outcome.results], failed=outcome.failed
    )
