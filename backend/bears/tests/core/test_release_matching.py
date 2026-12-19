"""Which Library tracks are which tracks of a Release (`bears.core.library.match_tracks`): by
MusicBrainz release track id, then recording id, then ISRC, then disc and track number with the
same title and a length within 3 seconds. Release tracks nothing matched are Missing tracks."""

from dataclasses import dataclass

from bears.core.library import ReleaseTrack, match_tracks


@dataclass
class Track:
    """What the matcher reads of a Library track (a `LibraryTrack` row has these fields)."""

    id: int
    title: str | None = None
    disc: int | None = None
    track: int | None = None
    length: float | None = None
    musicbrainz_releasetrackid: str | None = None
    musicbrainz_trackid: str | None = None
    isrc: str | None = None


def _release_track(position: int, title: str, **extra) -> ReleaseTrack:
    return ReleaseTrack(
        **{
            "disc": 1,
            "position": position,
            "title": title,
            "artist": "Pixies",
            "length": 180.0,
            "recording_id": None,
            "isrc": None,
            "release_track_id": None,
            **extra,
        }
    )


def _pairs(result) -> list[tuple[int, int]]:
    return sorted((release.position, track.id) for release, track in result.matches)


def test_a_release_track_id_matches_whatever_else_differs():
    release = [_release_track(1, "Debaser", release_track_id="rt-1")]
    tracks = [Track(id=7, title="Something else", track=9, musicbrainz_releasetrackid="rt-1")]

    result = match_tracks(tracks, release)

    assert _pairs(result) == [(1, 7)]
    assert result.missing == []
    assert result.unmatched == []


def test_a_recording_id_matches_when_the_release_track_id_doesnt():
    release = [_release_track(2, "Tame", recording_id="rec-2", release_track_id="rt-2")]
    tracks = [Track(id=3, musicbrainz_releasetrackid="other", musicbrainz_trackid="rec-2")]

    assert _pairs(match_tracks(tracks, release)) == [(2, 3)]


def test_an_isrc_matches_ignoring_case():
    release = [_release_track(3, "Wave of Mutilation", isrc="USAAA8900001")]
    tracks = [Track(id=4, isrc="usaaa8900001")]

    assert _pairs(match_tracks(tracks, release)) == [(3, 4)]


def test_an_id_match_wins_over_an_earlier_position_match():
    # Track 5 sits in position 1 by its tags, but its recording id says it is release track 2.
    release = [
        _release_track(1, "Debaser"),
        _release_track(2, "Debaser", recording_id="rec-2"),
    ]
    tracks = [Track(id=5, title="Debaser", track=1, length=180, musicbrainz_trackid="rec-2")]

    result = match_tracks(tracks, release)

    assert _pairs(result) == [(2, 5)]
    assert [m.position for m in result.missing] == [1]


def test_position_title_and_length_match_without_ids():
    release = [_release_track(1, "Debaser", length=172.0)]
    tracks = [Track(id=1, title="  debaser ", disc=1, track=1, length=170.5)]

    assert _pairs(match_tracks(tracks, release)) == [(1, 1)]


def test_a_track_with_no_disc_tag_counts_as_disc_one():
    release = [_release_track(1, "Debaser")]
    tracks = [Track(id=1, title="Debaser", disc=None, track=1, length=180)]

    assert _pairs(match_tracks(tracks, release)) == [(1, 1)]


def test_lengths_three_seconds_apart_still_match_but_not_more():
    release = [_release_track(1, "Debaser", length=180.0), _release_track(2, "Tame", length=180.0)]
    tracks = [
        Track(id=1, title="Debaser", track=1, length=183.0),
        Track(id=2, title="Tame", track=2, length=183.1),
    ]

    result = match_tracks(tracks, release)

    assert _pairs(result) == [(1, 1)]
    assert [m.position for m in result.missing] == [2]
    assert [t.id for t in result.unmatched] == [2]


def test_position_needs_the_same_title_disc_and_a_known_length():
    release = [
        _release_track(1, "Debaser"),
        _release_track(2, "Tame", disc=2),
        _release_track(3, "Wave of Mutilation"),
    ]
    tracks = [
        Track(id=1, title="Debaser (live)", track=1, length=180),
        Track(id=2, title="Tame", disc=1, track=2, length=180),
        Track(id=3, title="Wave of Mutilation", track=3, length=None),
    ]

    result = match_tracks(tracks, release)

    assert result.matches == []
    assert len(result.missing) == 3


def test_each_track_matches_one_release_track_at_most():
    # Two files of the same recording (a duplicate): one fills the release track, one is extra.
    release = [_release_track(1, "Debaser", recording_id="rec-1"), _release_track(2, "Tame")]
    tracks = [Track(id=1, musicbrainz_trackid="rec-1"), Track(id=2, musicbrainz_trackid="rec-1")]

    result = match_tracks(tracks, release)

    assert _pairs(result) == [(1, 1)]
    assert [t.id for t in result.unmatched] == [2]
    assert [m.position for m in result.missing] == [2]
