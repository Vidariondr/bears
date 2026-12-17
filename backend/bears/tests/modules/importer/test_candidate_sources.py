"""Each real Candidate source adapter, with only its HTTP reply faked: the JSON → Candidate
mapping (including confidence), the matching steps it reports, and that a failure yields []."""

from pathlib import Path

import pytest

from bears.modules.importer import candidate_sources
from bears.modules.importer.candidate_sources import (
    AcoustidSource,
    DeezerSource,
    ItunesSource,
    MusicBrainzSource,
)
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource


async def _network_down(*_args, **_kwargs) -> dict:
    raise RuntimeError("network down")


class _Steps:
    def __init__(self) -> None:
        self.seen: list[str] = []

    async def __call__(self, step: str) -> None:
        self.seen.append(step)


# --- iTunes ---------------------------------------------------------------------------------


async def test_itunes_maps_results_ranked_by_position_and_reports_its_step():
    async def _reply(_query: str) -> dict:
        return {
            "results": [
                {
                    "trackName": "Wave of Mutilation",
                    "artistName": "Pixies",
                    "collectionName": "Doolittle",
                    "trackNumber": 3,
                    "discNumber": 1,
                    "releaseDate": "1989-04-17T00:00:00Z",
                    "artworkUrl100": "https://example/image/thumb/abc/100x100bb.jpg",
                },
                {"trackName": "Wave of Mutilation (UK Surf)", "artistName": "Pixies"},
            ]
        }

    steps = _Steps()
    candidates = await ItunesSource(fetch=_reply).search("wave of mutilation", 10, steps)

    assert steps.seen == ["itunes_search"]
    assert [c.title for c in candidates] == ["Wave of Mutilation", "Wave of Mutilation (UK Surf)"]
    top = candidates[0]
    assert top.source == "itunes"
    assert top.confidence == pytest.approx(0.5)
    assert candidates[1].confidence == pytest.approx(0.49)
    assert (top.artist, top.album, top.album_artist) == ("Pixies", "Doolittle", "Pixies")
    assert (top.track, top.disc, top.year) == (3, 1, 1989)
    # The 1200×1200 version of the same artwork.
    assert top.cover_url == "https://example/image/thumb/abc/1200x1200bb.jpg"


async def test_itunes_respects_limit():
    async def _reply(_query: str) -> dict:
        return {"results": [{"trackName": "A"}, {"trackName": "B"}]}

    assert [c.title for c in await ItunesSource(fetch=_reply).search("x", 1)] == ["A"]


async def test_itunes_failure_returns_empty():
    assert await ItunesSource(fetch=_network_down).search("whatever", 10) == []


# --- Deezer ---------------------------------------------------------------------------------


async def test_deezer_maps_results_and_reports_its_step():
    async def _reply(_query: str) -> dict:
        return {
            "data": [
                {
                    "title": "Wave of Mutilation",
                    "artist": {"name": "Pixies"},
                    "album": {
                        "title": "Doolittle",
                        "cover_medium": "https://example/250x250.jpg",
                        "cover_xl": "https://example/1000x1000.jpg",
                    },
                },
                {"title": "Wave of Mutilation (Live)", "artist": {"name": "Pixies"}, "album": {}},
            ]
        }

    steps = _Steps()
    candidates = await DeezerSource(fetch=_reply).search("wave of mutilation", 10, steps)

    assert steps.seen == ["deezer_search"]
    assert len(candidates) == 2
    top = candidates[0]
    assert top.source == "deezer"
    assert top.confidence == pytest.approx(0.5)
    assert candidates[1].confidence == pytest.approx(0.49)
    assert (top.title, top.artist, top.album) == ("Wave of Mutilation", "Pixies", "Doolittle")
    assert top.cover_url == "https://example/1000x1000.jpg"


async def test_deezer_failure_returns_empty():
    assert await DeezerSource(fetch=_network_down).search("whatever", 10) == []


# --- MusicBrainz ----------------------------------------------------------------------------


async def test_musicbrainz_maps_score_and_fields():
    seen_limits: list[int] = []

    async def _reply(_query: str, limit: int) -> dict:
        seen_limits.append(limit)
        return {
            "recordings": [
                {
                    "id": "mb-track-1",
                    "title": "Wave of Mutilation",
                    "score": 95,
                    "artist-credit": [{"name": "Pixies"}],
                    "releases": [{"id": "mb-album-1", "title": "Doolittle"}],
                }
            ]
        }

    candidates = await MusicBrainzSource(fetch=_reply).search("wave of mutilation", 7)

    assert seen_limits == [7]
    assert len(candidates) == 1
    top = candidates[0]
    assert top.source == "musicbrainz"
    assert top.confidence == pytest.approx(0.95)
    assert (top.artist, top.album) == ("Pixies", "Doolittle")
    assert top.musicbrainz_trackid == "mb-track-1"
    assert top.musicbrainz_albumid == "mb-album-1"
    assert top.cover_url == "https://coverartarchive.org/release/mb-album-1/front-1200"


async def test_musicbrainz_recording_without_a_release_has_no_cover():
    async def _reply(_query: str, _limit: int) -> dict:
        return {"recordings": [{"id": "mb-track-1", "title": "Demo", "score": 80, "releases": []}]}

    [candidate] = await MusicBrainzSource(fetch=_reply).search("demo", 5)

    assert candidate.musicbrainz_albumid is None
    assert candidate.cover_url is None


async def test_musicbrainz_failure_returns_empty():
    assert await MusicBrainzSource(fetch=_network_down).search("whatever", 10) == []


# --- AcoustID (+ MusicBrainz follow-up) ------------------------------------------------------


_ACOUSTID_REPLY = {
    "results": [
        {"score": 0.4, "recordings": [{"id": "worse", "title": "Nope"}]},
        {
            "score": 0.95,
            "recordings": [
                {
                    "id": "mb-track-1",
                    "title": "Wave of Mutilation",
                    "artists": [{"name": "Pixies"}],
                    "releasegroups": [{"title": "Doolittle"}],
                }
            ],
        },
    ]
}


async def _acoustid_reply(_fingerprint: str, _duration: int) -> dict:
    return _ACOUSTID_REPLY


async def _recording_reply(_mbid: str) -> dict:
    return {"releases": [{"id": "mb-album-1", "title": "Doolittle"}]}


def _fingerprint(_path: Path) -> tuple[int, str]:
    return 180, "fake-fingerprint"


@pytest.fixture
def acoustid_key(monkeypatch):
    monkeypatch.setattr(candidate_sources.settings, "acoustid_api_key", "testkey")


async def test_acoustid_identifies_best_result_with_musicbrainz_album(acoustid_key):
    source = AcoustidSource(
        lookup_fingerprint=_acoustid_reply,
        lookup_recording=_recording_reply,
        fingerprint_file=_fingerprint,
    )
    steps = _Steps()

    candidates = await source.identify(Path("track.mp3"), steps)

    assert steps.seen == ["fingerprinting", "acoustid_lookup", "musicbrainz_lookup"]
    assert len(candidates) == 1
    top = candidates[0]
    assert top.source == "acoustid+musicbrainz"
    assert top.confidence == pytest.approx(0.95)
    assert (top.title, top.artist, top.album, top.album_artist) == (
        "Wave of Mutilation",
        "Pixies",
        "Doolittle",
        "Pixies",
    )
    assert top.musicbrainz_trackid == "mb-track-1"
    assert top.musicbrainz_albumid == "mb-album-1"
    assert top.cover_url == "https://coverartarchive.org/release/mb-album-1/front-1200"


async def test_acoustid_skips_a_higher_scoring_result_without_recordings(acoustid_key):
    async def reply(_fingerprint: str, _duration: int) -> dict:
        return {
            "results": [
                {"id": "fp-unlinked", "score": 1.0},
                {
                    "id": "fp-linked",
                    "score": 0.8,
                    "recordings": [{"id": "mb-track-2", "title": "Gymnopedie No 1"}],
                },
            ]
        }

    source = AcoustidSource(
        lookup_fingerprint=reply,
        lookup_recording=_recording_reply,
        fingerprint_file=_fingerprint,
    )

    candidates = await source.identify(Path("track.mp3"), _Steps())

    assert [(c.title, c.musicbrainz_trackid) for c in candidates] == [
        ("Gymnopedie No 1", "mb-track-2")
    ]
    assert candidates[0].confidence == pytest.approx(0.8)


async def test_acoustid_with_no_linked_recording_returns_empty(acoustid_key):
    async def reply(_fingerprint: str, _duration: int) -> dict:
        return {"status": "ok", "results": [{"id": "fp-unlinked", "score": 1.0}]}

    source = AcoustidSource(
        lookup_fingerprint=reply,
        lookup_recording=_recording_reply,
        fingerprint_file=_fingerprint,
    )
    steps = _Steps()

    assert await source.identify(Path("track.mp3"), steps) == []
    assert steps.seen == ["fingerprinting", "acoustid_lookup"]


async def test_acoustid_unconfigured_runs_no_steps_and_returns_empty(monkeypatch):
    monkeypatch.setattr(candidate_sources.settings, "acoustid_api_key", "")
    source = AcoustidSource(
        lookup_fingerprint=_acoustid_reply,
        lookup_recording=_recording_reply,
        fingerprint_file=_fingerprint,
    )
    steps = _Steps()

    assert await source.identify(Path("track.mp3"), steps) == []
    assert steps.seen == []


async def test_acoustid_lookup_failure_returns_empty(acoustid_key):
    source = AcoustidSource(
        lookup_fingerprint=_network_down,
        lookup_recording=_recording_reply,
        fingerprint_file=_fingerprint,
    )
    assert await source.identify(Path("track.mp3")) == []


async def test_acoustid_fingerprint_failure_returns_empty_before_lookup(acoustid_key):
    def _broken(_path: Path) -> tuple[int, str]:
        raise RuntimeError("fpcalc missing")

    source = AcoustidSource(
        lookup_fingerprint=_acoustid_reply,
        lookup_recording=_recording_reply,
        fingerprint_file=_broken,
    )
    steps = _Steps()

    assert await source.identify(Path("track.mp3"), steps) == []
    assert steps.seen == ["fingerprinting"]


async def test_acoustid_keeps_candidate_when_musicbrainz_follow_up_fails(acoustid_key):
    source = AcoustidSource(
        lookup_fingerprint=_acoustid_reply,
        lookup_recording=_network_down,
        fingerprint_file=_fingerprint,
    )

    candidates = await source.identify(Path("track.mp3"))

    assert len(candidates) == 1
    assert candidates[0].album == "Doolittle"  # from the AcoustID release group
    assert candidates[0].musicbrainz_albumid is None
    assert candidates[0].cover_url is None


async def test_search_only_source_identifies_nothing():
    async def _reply(_query: str) -> dict:
        return {"results": [{"trackName": "A"}]}

    assert await ItunesSource(fetch=_reply).identify(Path("track.mp3")) == []


# --- The interface's never-raise contract -----------------------------------------------------


async def test_a_raising_source_yields_empty_for_both_operations():
    source = FakeCandidateSource(fail=True)

    assert await source.search("anything", 10) == []
    assert await source.identify(Path("track.mp3")) == []


async def test_a_failing_step_report_is_not_swallowed():
    # The step callback commits to the DB; its failure is the job's, not the source's.
    async def _broken_step(_step: str) -> None:
        raise RuntimeError("db gone")

    with pytest.raises(RuntimeError, match="db gone"):
        await FakeCandidateSource(steps=["itunes_search"]).search("anything", 10, _broken_step)
