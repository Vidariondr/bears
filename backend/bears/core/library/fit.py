"""Which linked Library albums a recording fits: its recording is on the album's linked Release,
going by the cached tracklists only (no network). Feeds the importer's Library Candidates.

A recording fits a tracklist by MusicBrainz recording id, else ISRC, else normalised title with
a length within `LENGTH_TOLERANCE` (weaker: it "probably fits"). An album whose own track already
is that release track (`match_tracks`) makes the fit a duplicate; otherwise it fills a Missing
track."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library.grouping import _normalised
from bears.core.library.lookup import AlbumInLibrary, albums_by_key
from bears.core.library.matching import LENGTH_TOLERANCE, ReleaseTrack, match_tracks
from bears.core.library.models import LibraryReleaseLink, LibraryReleaseTracklist, LibraryTrack
from bears.core.library.releases import ReleaseLink, Tracklist, _as_tracklist

# Strongest first: a fit keeps the strongest rule any of the recordings matched by.
FIT_RULES = ("recording_id", "isrc", "title")


@dataclass(frozen=True)
class Recording:
    """What is known of one recording: from a Candidate, or a file's own tags."""

    title: str | None
    length: float | None  # seconds
    recording_id: str | None  # MusicBrainz recording id
    isrc: str | None
    # The album key the recording's own tags give it: that album is never a fit (it already
    # joins it as an Existing album).
    album_key: str | None = None


@dataclass(frozen=True)
class Fit:
    album: AlbumInLibrary
    link: ReleaseLink
    tracklist: Tracklist
    release_track: ReleaseTrack
    by: str  # one of FIT_RULES
    recording: int  # index of the recording (in the list `fits` was given) that fits best
    # The album's track that already is this release track (a duplicate); None: fills it.
    present: LibraryTrack | None

    @property
    def probable(self) -> bool:
        return self.by == "title"


def _same(a: str | None, b: str | None) -> bool:
    return bool(a and b and a.strip().casefold() == b.strip().casefold())


def _rule(recording: Recording, track: ReleaseTrack) -> str | None:
    if _same(recording.recording_id, track.recording_id):
        return "recording_id"
    if _same(recording.isrc, track.isrc):
        return "isrc"
    if (
        recording.title
        and track.title
        and _normalised(recording.title) == _normalised(track.title)
        and recording.length is not None
        and track.length is not None
        and abs(recording.length - track.length) <= LENGTH_TOLERANCE
    ):
        return "title"
    return None


def _best(
    recordings: Sequence[Recording], key: str, tracks: Sequence[ReleaseTrack]
) -> tuple[str, int, ReleaseTrack] | None:
    """The strongest (rule, recording index, release track) on this tracklist; ties go to the
    earlier recording, then the earlier release track."""
    best = None
    for index, recording in enumerate(recordings):
        if recording.album_key == key:
            continue
        for track in tracks:
            rule = _rule(recording, track)
            if rule is None:
                continue
            rank = (FIT_RULES.index(rule), index)
            if best is None or rank < best[0]:
                best = (rank, rule, index, track)
    return None if best is None else best[1:]


# Parsed tracklists, by (database, link id), valid while the row's fetched_at is unchanged: a
# Library with every album linked holds thousands, read again for every Incoming row served.
_parsed: dict[tuple[str, int], tuple[datetime, Tracklist]] = {}


async def _linked_tracklists(session: AsyncSession) -> list[tuple[str, ReleaseLink, Tracklist]]:
    """Every linked album with a cached tracklist: (album key, link, tracklist)."""
    rows = list(
        await session.execute(
            select(LibraryReleaseLink, LibraryReleaseTracklist.fetched_at).join(
                LibraryReleaseTracklist, LibraryReleaseTracklist.link_id == LibraryReleaseLink.id
            )
        )
    )
    database = str(session.bind.url) if session.bind is not None else ""
    stale = [
        link.id
        for link, fetched_at in rows
        if (cached := _parsed.get((database, link.id))) is None or cached[0] != fetched_at
    ]
    for start in range(0, len(stale), 500):
        for row in await session.scalars(
            select(LibraryReleaseTracklist).where(
                LibraryReleaseTracklist.link_id.in_(stale[start : start + 500])
            )
        ):
            _parsed[(database, row.link_id)] = (row.fetched_at, _as_tracklist(row))
    return [
        (
            link.album_key,
            ReleaseLink(source=link.source, release_id=link.release_id, origin=link.origin),
            _parsed[(database, link.id)][1],
        )
        for link, _ in rows
    ]


async def fits(session: AsyncSession, recordings: Sequence[Recording]) -> list[Fit]:
    """The linked Library albums any of these recordings fits, one Fit per album (its strongest
    match). Only albums with a cached tracklist are considered."""
    found = []
    for key, link, tracklist in await _linked_tracklists(session):
        best = _best(recordings, key, tracklist.tracks)
        if best is not None:
            found.append((key, link, tracklist, best))
    if not found:
        return []
    albums = await albums_by_key(session, [key for key, *_ in found])
    result = []
    for key, link, tracklist, (rule, index, track) in found:
        album = albums.get(key)
        if album is None:
            continue
        matches = match_tracks(album.tracks, tracklist.tracks).matches
        present = next((library for release, library in matches if release is track), None)
        result.append(Fit(album, link, tracklist, track, rule, index, present))
    return result
