"""Which Library tracks are which tracks of a Release: a pure function of their tags and the
Release's tracklist, shared by the album view (Missing tracks), Library Candidates and Link all."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from bears.core.library.grouping import _normalised

LENGTH_TOLERANCE = 3.0  # seconds: a rip and the Release's own length rarely agree to the second


@dataclass(frozen=True)
class ReleaseTrack:
    """One track of a Release's tracklist, as MusicBrainz or Deezer gives it."""

    disc: int
    position: int  # the track number on its disc
    title: str | None
    artist: str | None
    length: float | None  # seconds
    recording_id: str | None  # MusicBrainz recording id (the `musicbrainz_trackid` tag)
    isrc: str | None
    release_track_id: str | None  # MusicBrainz track id, or Deezer's track id


class MatchableTrack(Protocol):
    """What the matcher reads of a Library track (a `LibraryTrack` row has all of it)."""

    @property
    def title(self) -> str | None: ...
    @property
    def disc(self) -> int | None: ...
    @property
    def track(self) -> int | None: ...
    @property
    def length(self) -> float | None: ...
    @property
    def musicbrainz_releasetrackid(self) -> str | None: ...
    @property
    def musicbrainz_trackid(self) -> str | None: ...
    @property
    def isrc(self) -> str | None: ...


@dataclass(frozen=True)
class TrackMatch[T: MatchableTrack]:
    matches: list[tuple[ReleaseTrack, T]]  # in tracklist order
    missing: list[ReleaseTrack]  # the Missing tracks: no Library track is them
    unmatched: list[T]  # Library tracks that are none of the Release's tracks


def _same_id(a: str | None, b: str | None) -> bool:
    return bool(a and b and a.strip().casefold() == b.strip().casefold())


def _by_release_track_id(track: MatchableTrack, release: ReleaseTrack) -> bool:
    return _same_id(track.musicbrainz_releasetrackid, release.release_track_id)


def _by_recording_id(track: MatchableTrack, release: ReleaseTrack) -> bool:
    return _same_id(track.musicbrainz_trackid, release.recording_id)


def _by_isrc(track: MatchableTrack, release: ReleaseTrack) -> bool:
    return _same_id(track.isrc, release.isrc)


def _by_position(track: MatchableTrack, release: ReleaseTrack) -> bool:
    return (
        (track.disc or 1) == release.disc
        and track.track == release.position
        and bool(track.title)
        and _normalised(track.title) == _normalised(release.title)
        and track.length is not None
        and release.length is not None
        and abs(track.length - release.length) <= LENGTH_TOLERANCE
    )


_RULES: list[Callable[[MatchableTrack, ReleaseTrack], bool]] = [
    _by_release_track_id,
    _by_recording_id,
    _by_isrc,
    _by_position,
]


def match_tracks[T: MatchableTrack](
    library_tracks: Sequence[T], release_tracks: Sequence[ReleaseTrack], *, strict: bool = False
) -> TrackMatch[T]:
    """Pair each release track with at most one Library track and the other way round, trying
    every pair against the strongest rule before any weaker one: release track id, recording id,
    ISRC, then same disc (no disc tag: disc 1) and track number, same title (ignoring case and
    spacing) and a length within `LENGTH_TOLERANCE`. `strict`: by that last rule alone (Link
    all's test of whether the files fit a Release they don't name)."""
    paired: dict[int, int] = {}  # release index -> library index
    taken: set[int] = set()
    for rule in [_by_position] if strict else _RULES:
        for r, release in enumerate(release_tracks):
            if r in paired:
                continue
            for t, track in enumerate(library_tracks):
                if t not in taken and rule(track, release):
                    paired[r] = t
                    taken.add(t)
                    break
    return TrackMatch(
        matches=[(release_tracks[r], library_tracks[paired[r]]) for r in sorted(paired)],
        missing=[release for r, release in enumerate(release_tracks) if r not in paired],
        unmatched=[track for t, track in enumerate(library_tracks) if t not in taken],
    )
