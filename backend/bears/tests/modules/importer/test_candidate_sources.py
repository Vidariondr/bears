"""Each real Candidate source adapter, with only its HTTP reply faked: the JSON → Candidate
mapping (including confidence), the matching steps it reports, and that a failure yields [].

Mapping tests go through the real client functions and answer with recorded real responses
(`tests/fixtures/http/`, via `http_wire`). Hand-built replies remain only for what the recordings
don't show (an AcoustID result with no linked recording, a release-less recording), and say so."""

from pathlib import Path

import httpx
import pytest

from bears.core.tags import TrackTags, write_tags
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


async def test_itunes_gives_no_separate_artists(http_wire):
    http_wire.respond(recorded("itunes/search_song"))

    [top, *_] = await ItunesSource().search("Pixies Wave of Mutilation", 10)

    assert (top.artists, top.album_artists) == ([], [])


async def test_itunes_takes_album_artist_from_the_collection_artist(http_wire):
    # The recorded results have no collectionArtistName (iTunes sends it only when it differs
    # from the track artist): added by hand, as a compilation track would have it.
    reply = recorded("itunes/search_song")
    reply["results"][0]["collectionArtistName"] = "Various Artists"
    http_wire.respond(reply)

    [top, *_] = await ItunesSource().search("Pixies Wave of Mutilation", 10)

    assert (top.artist, top.album_artist) == ("Pixies", "Various Artists")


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


async def test_deezer_takes_album_artist_from_the_album_when_it_names_one(http_wire):
    # A track search's album carries no artist (recorded): added by hand, as the album lookup has.
    reply = recorded("deezer/search_track")
    reply["data"][0]["album"]["artist"] = {"name": "Various Artists"}
    http_wire.respond(reply)

    first, second, *_ = await DeezerSource().search("Pixies Wave of Mutilation", 10)

    assert (first.artist, first.album_artist) == ("Pixies", "Various Artists")
    assert second.album_artist == "Pixies"  # the track artist, when the album names none
    assert (first.artists, first.album_artists) == ([], [])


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
    # Its Release is an undated live bootleg: track 12 (offset 11), no year, but still offered.
    assert (top.disc, top.track, top.year) == (1, 12, None)
    assert top.musicbrainz_releasetrackid == "72534bcf-23fd-30e5-b7e4-aac8a76a9277"
    assert top.release_type == "Live"


def _nin_search_candidates(candidates, title):
    return [c for c in candidates if c.title == title]


async def test_musicbrainz_search_gives_at_most_two_releases_per_recording(http_wire):
    http_wire.respond(recorded("musicbrainz/search_recordings_nin"))

    candidates = await MusicBrainzSource().search("Nine Inch Nails 999,999", 10)

    # One request: each Release's medium, track and type come with the search.
    assert len(http_wire.requests) == 1
    # "Hypercloser" is on 3 Releases: the official Album first, then the earlier-dated of the
    # two Compilations; the third (2019) is cut.
    hypercloser = _nin_search_candidates(
        candidates, "Hypercloser (Nine Inch Nails vs. Nine Inch Nails)"
    )
    assert [(c.album, c.year, c.track, c.release_type) for c in hypercloser] == [
        ("Bootleg Is Resistance, Volume I", 2008, 1, None),
        (
            "Bootleg is Resistance [complete vol. I, II & III re-issue]",
            2008,
            1,
            "Compilation · Remix",
        ),
    ]
    assert [c.musicbrainz_albumid for c in hypercloser] == [
        "5b27020b-db8f-483e-9223-6f710e5a5425",
        "1b2a7d1d-3e20-4629-864d-77750d6cd4cf",
    ]
    assert hypercloser[0].confidence == pytest.approx(0.95)
    assert hypercloser[1].confidence == pytest.approx(0.94)
    # Every recording with one Release still gives one Candidate: 5 of them, plus 2.
    assert len(candidates) == 7


async def test_musicbrainz_search_takes_disc_and_track_from_the_release(http_wire):
    http_wire.respond(recorded("musicbrainz/search_recordings_nin"))

    candidates = await MusicBrainzSource().search("Nine Inch Nails 999,999", 10)

    [paper_nickels] = [c for c in candidates if c.album == "Paper Nickels"]
    assert (paper_nickels.disc, paper_nickels.track, paper_nickels.year) == (2, 9, 2013)
    assert paper_nickels.musicbrainz_releasetrackid == "0324108c-5c04-49f3-83cb-9661f5610ae3"
    assert paper_nickels.release_type is None  # a plain Album
    [ep] = [c for c in candidates if c.album == "life around death"]
    assert ep.release_type == "EP"


async def test_musicbrainz_album_title_and_id_name_the_same_release(http_wire):
    reply = recorded("musicbrainz/search_recordings_nin")
    http_wire.respond(reply)

    candidates = await MusicBrainzSource().search("Nine Inch Nails 999,999", 10)

    titles = {r["id"]: r["title"] for rec in reply["recordings"] for r in rec["releases"]}
    assert [c.album for c in candidates] == [titles[c.musicbrainz_albumid] for c in candidates]


async def test_musicbrainz_recording_without_a_release_has_no_cover():
    # Hand-built: none of the recorded recordings lacks a release.
    async def _reply(_query: str, _limit: int) -> dict:
        return {"recordings": [{"id": "mb-track-1", "title": "Demo", "score": 80, "releases": []}]}

    [candidate] = await MusicBrainzSource(fetch=_reply).search("demo", 5)

    assert candidate.musicbrainz_albumid is None
    assert candidate.cover_url is None
    assert (candidate.album, candidate.year, candidate.track) == (None, None, None)


# "We Found Love (Calvin Harris extended mix)", credited "Rihanna feat. Calvin Harris", on
# Rihanna's album Talk That Talk.
_FEAT_RECORDING = "80c7772f-0a28-4d1a-80c2-983c245730ce"


async def test_musicbrainz_proposes_the_whole_credit_and_each_credited_artist(http_wire):
    http_wire.respond(recorded("musicbrainz/search_recordings_feat"))

    candidates = await MusicBrainzSource().search("Rihanna We Found Love Calvin Harris", 10)

    [feat] = [c for c in candidates if c.musicbrainz_trackid == _FEAT_RECORDING]
    assert feat.artist == "Rihanna feat. Calvin Harris"
    assert feat.artists == ["Rihanna", "Calvin Harris"]
    # The album's own credit, not the track's: else Navidrome would make it a separate album.
    assert (feat.album, feat.album_artist, feat.album_artists) == (
        "Talk That Talk",
        "Rihanna",
        ["Rihanna"],
    )


async def test_musicbrainz_album_artist_is_the_recordings_when_the_release_credits_no_one(
    http_wire,
):
    # A search leaves out a Release's credit when it is the recording's (Paper Nickels has none).
    http_wire.respond(recorded("musicbrainz/search_recordings_nin"))

    candidates = await MusicBrainzSource().search("Nine Inch Nails 999,999", 10)

    [paper_nickels] = [c for c in candidates if c.album == "Paper Nickels"]
    assert paper_nickels.album_artist == paper_nickels.artist
    assert paper_nickels.album_artists == paper_nickels.artists != []


async def test_musicbrainz_failure_returns_empty():
    assert await MusicBrainzSource(fetch=_network_down).search("whatever", 10) == []


# --- AcoustID (+ MusicBrainz follow-up) ------------------------------------------------------

# The recordings are Nine Inch Nails, "999,999" (manual-env recording A), on 8 Releases of The
# Slip: seven from 2008 (one a Pseudo-Release), one 2025 reissue, each with it as disc 1 track 1.
_NIN_RECORDING = "30f3f33e-8d0c-4e69-8539-cbd701d18f28"
_NIN_RELEASE = "12b57d46-a192-499e-a91f-7da66790a1c1"  # The Slip, 2008-05-05: the earliest
_NIN_REISSUE = "d3252f73-5a42-4ab7-b20a-4d65debd8b10"  # The Slip, 2025-12-17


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


def _acoustid_with(lookup_recording, album_tag=None) -> AcoustidSource:
    return AcoustidSource(
        lookup_fingerprint=_acoustid_reply,
        lookup_recording=lookup_recording,
        fingerprint_file=_fingerprint,
        album_tag=lambda _path: album_tag,
    )


@pytest.fixture
def acoustid_key(monkeypatch):
    monkeypatch.setattr(candidate_sources.settings, "acoustid_api_key", "testkey")


async def test_acoustid_gives_one_candidate_per_distinct_release(acoustid_key, http_wire):
    http_wire.respond(_recorded_services)
    source = AcoustidSource(fingerprint_file=_fingerprint, album_tag=lambda _path: None)
    steps = _Steps()

    candidates = await source.identify(Path("track.mp3"), steps)

    assert steps.seen == ["fingerprinting", "acoustid_lookup", "musicbrainz_lookup"]
    assert [r.url.host for r in http_wire.requests] == ["api.acoustid.org", "musicbrainz.org"]
    assert http_wire.requests[1].url.params["inc"] == (
        "releases+artist-credits+media+release-groups"
    )
    # Releases that would write the same tags make one Candidate, the earliest official: the
    # four 2008 ones without a comment are one. A comment (the Release's disambiguation) is a
    # tag, so each 2008 edition with one is its own; the Pseudo-Release ranks last.
    assert [(c.album, c.album_comment, c.year, c.disc, c.track) for c in candidates] == [
        ("The Slip", "track specific artwork", 2008, 1, 1),
        ("The Slip", None, 2008, 1, 1),
        ("The Slip", "limited edition", 2008, 1, 1),
        ("The Slip", None, 2025, 1, 1),
        ("The Slip", "Limited edition audio only", 2008, 1, 1),
    ]
    first, reissue = candidates[0], candidates[3]
    assert first.source == "acoustid+musicbrainz"
    # The better of the two AcoustID results, stepping down per rank (the reissue is 4th).
    assert first.confidence == pytest.approx(0.9980293)
    assert reissue.confidence == pytest.approx(0.9680293)
    assert (first.title, first.artist, first.album_artist) == (
        "999,999",
        "Nine Inch Nails",
        "Nine Inch Nails",
    )
    assert first.musicbrainz_trackid == reissue.musicbrainz_trackid == _NIN_RECORDING
    assert first.musicbrainz_albumid == _NIN_RELEASE
    assert first.musicbrainz_releasetrackid == "311f950d-9954-35ff-904c-636a2a06c276"
    assert first.cover_url == f"https://coverartarchive.org/release/{_NIN_RELEASE}/front-1200"
    assert reissue.musicbrainz_albumid == _NIN_REISSUE
    assert reissue.musicbrainz_releasetrackid == "e7312f71-d59c-4924-9685-b089c4c6bc30"
    assert reissue.cover_url == f"https://coverartarchive.org/release/{_NIN_REISSUE}/front-1200"
    assert first.release_type is reissue.release_type is None


async def test_acoustid_candidate_proposes_its_releases_year_and_track(acoustid_key):
    # Manual-env recording E: its one Release is Pretentious Game OST (2011), track 1 of 3.
    async def reply(_mbid: str) -> dict:
        return recorded("musicbrainz/lookup_recording_e")

    [candidate] = await _acoustid_with(reply).identify(Path("track.mp3"))

    assert (candidate.album, candidate.year, candidate.disc, candidate.track) == (
        "Pretentious Game OST",
        2011,
        1,
        1,
    )
    assert candidate.musicbrainz_albumid == "4ec4805d-5693-4c2d-bcb5-e9430d89fc22"
    assert candidate.musicbrainz_releasetrackid == "7ebf7616-4f10-4816-818e-6c600b544b5f"
    assert candidate.release_type == "Soundtrack"


async def test_acoustid_candidate_takes_its_artists_from_the_musicbrainz_credit(acoustid_key):
    # The AcoustID reply names Nine Inch Nails; the MusicBrainz lookup answers for the featured
    # recording instead, and its credit is what the Candidate proposes.
    async def reply(_mbid: str) -> dict:
        return recorded("musicbrainz/lookup_recording_feat")

    [candidate] = await _acoustid_with(reply).identify(Path("track.mp3"))

    assert (candidate.artist, candidate.artists) == (
        "Rihanna feat. Calvin Harris",
        ["Rihanna", "Calvin Harris"],
    )
    assert (candidate.album, candidate.album_artist, candidate.album_artists) == (
        "Talk That Talk",
        "Rihanna",
        ["Rihanna"],
    )


def _hypercloser_as_a_lookup() -> dict:
    """The NIN search's "Hypercloser" recording: 3 Releases with different titles, the only
    recording that has them. A search lists a Release's track the way a lookup does, under
    "track" instead of "tracks", which the source reads either way."""
    [recording] = [
        r
        for r in recorded("musicbrainz/search_recordings_nin")["recordings"]
        if r["title"].startswith("Hypercloser")
    ]
    return recording


@pytest.mark.parametrize(
    ("album_tag", "expected_first"),
    [
        (None, "Bootleg Is Resistance, Volume I"),
        # Equal ignoring case and whitespace: the file's own album wins, even a Compilation.
        ("  closer TO   bored ", "Closer to Bored"),
    ],
)
async def test_acoustid_puts_the_release_matching_the_files_album_first(
    acoustid_key, album_tag, expected_first
):
    async def reply(_mbid: str) -> dict:
        return _hypercloser_as_a_lookup()

    candidates = await _acoustid_with(reply, album_tag).identify(Path("track.mp3"))

    assert candidates[0].album == expected_first
    assert len(candidates) == 3


async def test_acoustid_keeps_at_most_five_releases(acoustid_key):
    # The NIN lookup with each Release dated a different year, so none merge: 8 distinct.
    async def reply(_mbid: str) -> dict:
        recording = recorded("musicbrainz/lookup_recording")
        for year, release in enumerate(recording["releases"], start=2001):
            release["date"] = str(year)
        return recording

    candidates = await _acoustid_with(reply).identify(Path("track.mp3"))

    # Official Albums by date; the Pseudo-Release (2003) ranks after them and is cut.
    assert [c.year for c in candidates] == [2001, 2002, 2004, 2005, 2006]


async def test_acoustid_reads_the_files_album_tag(acoustid_key, audio_file, tmp_path):
    path = audio_file("mp3", tmp_path / "track.mp3")
    write_tags(path, TrackTags(album="Closer to Bored"))

    async def reply(_mbid: str) -> dict:
        return _hypercloser_as_a_lookup()

    source = AcoustidSource(
        lookup_fingerprint=_acoustid_reply,
        lookup_recording=reply,
        fingerprint_file=_fingerprint,
    )

    candidates = await source.identify(path)

    assert candidates[0].album == "Closer to Bored"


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

    async def recording_e(_mbid: str) -> dict:
        return recorded("musicbrainz/lookup_recording_e")

    source = AcoustidSource(
        lookup_fingerprint=reply,
        lookup_recording=recording_e,
        fingerprint_file=_fingerprint,
        album_tag=lambda _path: None,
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
    # No Release, so nothing that would have to come from one.
    assert candidates[0].musicbrainz_albumid is None
    assert candidates[0].musicbrainz_releasetrackid is None
    assert (candidates[0].year, candidates[0].track) == (None, None)
    assert candidates[0].cover_url is None
    # AcoustID's own artist list stands in for the credit.
    assert (candidates[0].artist, candidates[0].artists) == ("Nine Inch Nails", ["Nine Inch Nails"])
    assert candidates[0].album_artists == ["Nine Inch Nails"]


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


async def test_musicbrainz_search_gives_each_recording_s_isrc(http_wire):
    http_wire.respond(recorded("musicbrainz/search_recordings_nin"))

    candidates = await MusicBrainzSource().search("Nine Inch Nails 999,999", 10)

    # Two of the recordings name an ISRC (Library Candidates match on it); the rest have none.
    assert sorted(c.isrc for c in candidates if c.isrc) == ["QZNWW2525910", "QZZ7W2674703"]
