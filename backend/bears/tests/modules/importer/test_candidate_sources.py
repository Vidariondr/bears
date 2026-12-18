"""Each real Candidate source adapter, with only its HTTP reply faked: the JSON → Candidate
mapping (including confidence), the matching steps it reports, and that a failure yields [].

Mapping tests go through the real client functions and answer with recorded real responses
(`tests/fixtures/http/`, via `http_wire`). Hand-built replies remain only for what the recordings
don't show (an AcoustID result with no linked recording, a release-less recording), and say so."""

from pathlib import Path

import httpx
import pytest

from bears.modules.importer import candidate_sources
from bears.modules.importer.candidate_sources import (
    AcoustidSource,
    DeezerSource,
    ItunesSource,
    MusicBrainzSource,
)
from bears.tests.http_wire import recorded
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource


async def _network_down(*_args, **_kwargs) -> dict:
    raise RuntimeError("network down")


class _Steps:
    def __init__(self) -> None:
        self.seen: list[str] = []

    async def __call__(self, step: str) -> None:
        self.seen.append(step)


# --- iTunes ---------------------------------------------------------------------------------


async def test_itunes_maps_results_ranked_by_position_and_reports_its_step(http_wire):
    http_wire.respond(recorded("itunes/search_song"))
    steps = _Steps()

    candidates = await ItunesSource().search("Pixies Wave of Mutilation", 10, steps)

    assert steps.seen == ["itunes_search"]
    assert [c.title for c in candidates] == [
        "Wave of Mutilation",
        "Wave of Mutilation (UK Surf)",
        "Wave Of Mutilation (UK Surf - 2026 Remaster)",
    ]
    top = candidates[0]
    assert top.source == "itunes"
    assert top.confidence == pytest.approx(0.5)
    assert candidates[1].confidence == pytest.approx(0.49)
    assert (top.artist, top.album, top.album_artist) == ("Pixies", "Doolittle", "Pixies")
    assert (top.track, top.disc, top.year) == (3, 1, 1989)
    # The 1200×1200 version of the same artwork.
    assert top.cover_url == (
        "https://is1-ssl.mzstatic.com/image/thumb/Music211/v4/34/07/72/"
        "34077276-8f67-c638-8c4f-73dd89d2dfab/5014436905025.png/1200x1200bb.jpg"
    )


async def test_itunes_respects_limit(http_wire):
    http_wire.respond(recorded("itunes/search_song"))

    candidates = await ItunesSource().search("Pixies Wave of Mutilation", 1)

    assert [c.title for c in candidates] == ["Wave of Mutilation"]


async def test_itunes_failure_returns_empty(http_wire):
    http_wire.respond(lambda _request: httpx.Response(503))

    assert await ItunesSource().search("whatever", 10) == []


# --- Deezer ---------------------------------------------------------------------------------


async def test_deezer_maps_results_and_reports_its_step(http_wire):
    http_wire.respond(recorded("deezer/search_track"))
    steps = _Steps()

    candidates = await DeezerSource().search("Pixies Wave of Mutilation", 10, steps)

    assert steps.seen == ["deezer_search"]
    assert [(c.title, c.album) for c in candidates] == [
        ("Wave of Mutilation", "Doolittle"),
        ("Wave Of Mutilation (UK Surf)", "Complete B Sides"),
        ("Wave Of Mutilation (UK Surf)", "Doolittle 25: B-Sides, Peel Sessions And Demos"),
    ]
    top = candidates[0]
    assert top.source == "deezer"
    assert top.confidence == pytest.approx(0.5)
    assert candidates[1].confidence == pytest.approx(0.49)
    assert (top.artist, top.album_artist) == ("Pixies", "Pixies")
    # cover_xl: the largest Deezer offers.
    assert top.cover_url == (
        "https://cdn-images.dzcdn.net/images/cover/4ca682e61a245cb93065a0e4ec61e404/"
        "1000x1000-000000-80-0-0.jpg"
    )


async def test_deezer_failure_returns_empty():
    assert await DeezerSource(fetch=_network_down).search("whatever", 10) == []


# --- MusicBrainz ----------------------------------------------------------------------------


async def test_musicbrainz_maps_score_and_fields(http_wire):
    http_wire.respond(recorded("musicbrainz/search_recordings"))

    candidates = await MusicBrainzSource().search("Pixies Wave of Mutilation", 7)

    assert http_wire.request.url.params["limit"] == "7"
    assert [(c.artist, c.confidence) for c in candidates] == [
        ("Arcade Fire", pytest.approx(1.0)),
        ("Bad Cactus Brass Band", pytest.approx(1.0)),
        ("Vine", pytest.approx(0.89)),
    ]
    top = candidates[0]
    assert top.source == "musicbrainz"
    assert (top.title, top.album, top.album_artist) == (
        "Wave of Mutilation (Pixies)",
        "2008-02-11: Shinkiba Studio Coast, Tokyo, Japan",
        "Arcade Fire",
    )
    assert top.musicbrainz_trackid == "c9645152-1452-4e33-a1ae-a90d76cdab98"
    assert top.musicbrainz_albumid == "6e561d34-c4e6-4cb0-a687-052a314aaaa2"
    assert top.cover_url == (
        "https://coverartarchive.org/release/6e561d34-c4e6-4cb0-a687-052a314aaaa2/front-1200"
    )


async def test_musicbrainz_recording_without_a_release_has_no_cover():
    # Hand-built: none of the recorded recordings lacks a release.
    async def _reply(_query: str, _limit: int) -> dict:
        return {"recordings": [{"id": "mb-track-1", "title": "Demo", "score": 80, "releases": []}]}

    [candidate] = await MusicBrainzSource(fetch=_reply).search("demo", 5)

    assert candidate.musicbrainz_albumid is None
    assert candidate.cover_url is None


async def test_musicbrainz_failure_returns_empty():
    assert await MusicBrainzSource(fetch=_network_down).search("whatever", 10) == []


# --- AcoustID (+ MusicBrainz follow-up) ------------------------------------------------------

# The recordings are Nine Inch Nails, "999,999" (manual-env recording A).
_NIN_RECORDING = "30f3f33e-8d0c-4e69-8539-cbd701d18f28"
_NIN_RELEASE = "12b57d46-a192-499e-a91f-7da66790a1c1"


def _recorded_services(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.acoustid.org":
        return httpx.Response(200, json=recorded("acoustid/lookup"))
    if request.url.path == f"/ws/2/recording/{_NIN_RECORDING}":
        return httpx.Response(200, json=recorded("musicbrainz/lookup_recording"))
    return httpx.Response(404)


async def _acoustid_reply(_fingerprint: str, _duration: int) -> dict:
    return recorded("acoustid/lookup")


async def _recording_reply(_mbid: str) -> dict:
    return recorded("musicbrainz/lookup_recording")


def _fingerprint(_path: Path) -> tuple[int, str]:
    request = recorded("acoustid/lookup_request")
    return request["duration"], request["fingerprint"]


@pytest.fixture
def acoustid_key(monkeypatch):
    monkeypatch.setattr(candidate_sources.settings, "acoustid_api_key", "testkey")


async def test_acoustid_identifies_best_result_with_musicbrainz_album(acoustid_key, http_wire):
    http_wire.respond(_recorded_services)
    source = AcoustidSource(fingerprint_file=_fingerprint)
    steps = _Steps()

    candidates = await source.identify(Path("track.mp3"), steps)

    assert steps.seen == ["fingerprinting", "acoustid_lookup", "musicbrainz_lookup"]
    assert [r.url.host for r in http_wire.requests] == ["api.acoustid.org", "musicbrainz.org"]
    assert len(candidates) == 1
    top = candidates[0]
    assert top.source == "acoustid+musicbrainz"
    # The better of the two results.
    assert top.confidence == pytest.approx(0.9980293)
    assert (top.title, top.artist, top.album, top.album_artist) == (
        "999,999",
        "Nine Inch Nails",
        "The Slip",
        "Nine Inch Nails",
    )
    assert top.musicbrainz_trackid == _NIN_RECORDING
    assert top.musicbrainz_albumid == _NIN_RELEASE
    assert top.cover_url == f"https://coverartarchive.org/release/{_NIN_RELEASE}/front-1200"


async def test_acoustid_skips_a_higher_scoring_result_without_recordings(acoustid_key):
    # Hand-built: the recording has no unlinked result (AcoustID often scores one highest).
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
    # Hand-built, as above.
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
    assert candidates[0].album == "The Slip"  # from the AcoustID release group
    assert candidates[0].musicbrainz_albumid is None
    assert candidates[0].cover_url is None


async def test_search_only_source_identifies_nothing():
    async def _reply(_query: str) -> dict:
        return recorded("itunes/search_song")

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
