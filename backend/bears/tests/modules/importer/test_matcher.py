from pathlib import Path

import pytest

from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import matcher
from bears.modules.importer.schemas import TrackCandidate
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource

WAVE_ITUNES = TrackCandidate(
    source="itunes", confidence=0.5, title="Wave of Mutilation", artist="Pixies", album="Doolittle"
)
WAVE_DEEZER = WAVE_ITUNES.model_copy(update={"source": "deezer"})
WAVE_ACOUSTID = TrackCandidate(
    source="acoustid+musicbrainz",
    confidence=0.95,
    title="Wave of Mutilation",
    artist="Pixies",
    album="Doolittle",
    musicbrainz_trackid="mb-track-1",
)


@pytest.fixture
def incoming(tmp_path, audio_file):
    """A real audio file in the import folder carrying the given tags (none by default)."""

    def _make(name: str = "matter.mp3", **tags) -> Path:
        path = audio_file(name.rsplit(".", 1)[1], tmp_path / "import" / name)
        if tags:
            write_tags(path, TrackTags(**tags))
        return path

    return _make


async def test_tags_only_fallback_when_every_source_fails(candidate_sources, incoming):
    candidate_sources(
        identify=[FakeCandidateSource(fail=True)],
        match_search=[FakeCandidateSource(fail=True), FakeCandidateSource(fail=True)],
    )

    candidates = await matcher.gather_candidates(
        incoming(title="Wave", artist="Pixies", album="Doolittle")
    )

    assert len(candidates) == 1
    assert candidates[0].source == "tags-only"
    assert candidates[0].title == "Wave"


async def test_text_search_candidates_rank_above_tags_only(candidate_sources, incoming):
    candidate_sources(
        match_search=[FakeCandidateSource(search_results=[WAVE_ITUNES]), FakeCandidateSource()]
    )

    candidates = await matcher.gather_candidates(
        incoming(title="Wave of Mutilation", artist="Pixies")
    )

    assert candidates[0].source == "itunes"
    assert candidates[-1].source == "tags-only"
    assert candidates[0].confidence >= candidates[-1].confidence


async def test_search_hit_for_a_different_song_ranks_below_the_files_own_tags(
    candidate_sources, incoming
):
    other_song = TrackCandidate(
        source="itunes", confidence=0.5, title="Pure Wave Motion", artist="Relaxing Sounds"
    )
    candidate_sources(match_search=[FakeCandidateSource(search_results=[other_song])])

    candidates = await matcher.gather_candidates(
        incoming(title="Pure Tone", artist="The Oscillators")
    )

    assert [(c.source, c.title) for c in candidates] == [
        ("tags-only", "Pure Tone"),
        ("itunes", "Pure Wave Motion"),
    ]


@pytest.mark.parametrize(
    ("hit_title", "hit_artist"),
    [
        ("Pure Tone (Remastered)", "the oscillators"),
        ("Pure Tone [Live]", "The Oscillators feat. Sine Choir"),
        ("Püre Tone!", "The  Oscillators ft. Someone"),
        ("Pure Tone", "The Oscillators feat.Someone"),
        ("Pure Tone", "The Oscillators'"),
    ],
)
async def test_search_hit_that_agrees_after_normalising_ranks_above_tags_only(
    candidate_sources, incoming, hit_title, hit_artist
):
    hit = TrackCandidate(source="itunes", confidence=0.5, title=hit_title, artist=hit_artist)
    candidate_sources(match_search=[FakeCandidateSource(search_results=[hit])])

    candidates = await matcher.gather_candidates(
        incoming(title="Pure Tone", artist="The Oscillators")
    )

    assert [c.source for c in candidates] == ["itunes", "tags-only"]
    assert candidates[0].confidence == pytest.approx(0.5)


async def test_search_hit_still_outranks_a_file_with_only_a_title_tag(candidate_sources, incoming):
    other_song = TrackCandidate(
        source="itunes", confidence=0.5, title="Pure Wave Motion", artist="Relaxing Sounds"
    )
    candidate_sources(match_search=[FakeCandidateSource(search_results=[other_song])])

    candidates = await matcher.gather_candidates(incoming(title="Pure Tone"))

    assert [c.source for c in candidates] == ["itunes", "tags-only"]
    assert candidates[0].confidence == pytest.approx(0.5)


async def test_matching_takes_only_the_best_hit_of_each_text_search(candidate_sources, incoming):
    runner_up = WAVE_ITUNES.model_copy(update={"title": "Wave (UK Surf)", "confidence": 0.49})
    candidate_sources(match_search=[FakeCandidateSource(search_results=[WAVE_ITUNES, runner_up])])

    candidates = await matcher.gather_candidates(
        incoming(title="Wave of Mutilation", artist="Pixies")
    )

    assert [c.source for c in candidates] == ["itunes", "tags-only"]


async def test_text_search_query_comes_from_tags(candidate_sources, incoming):
    itunes, deezer = FakeCandidateSource(), FakeCandidateSource()
    candidate_sources(match_search=[itunes, deezer])

    await matcher.gather_candidates(incoming(title="Wave", artist="Pixies"))

    assert itunes.queries == deezer.queries == ["Pixies Wave"]


async def test_dedupe_collapses_identical_matches_from_two_sources(candidate_sources, incoming):
    candidate_sources(
        match_search=[
            FakeCandidateSource(search_results=[WAVE_ITUNES]),
            FakeCandidateSource(search_results=[WAVE_DEEZER]),
        ]
    )

    candidates = await matcher.gather_candidates(incoming(title="Wave", artist="Pixies"))

    # both searches agree exactly -> deduped to one, plus the tags-only fallback = 2 total
    assert len(candidates) == 2


async def test_identified_candidate_ranks_first_and_seeds_the_text_search(
    candidate_sources, incoming
):
    itunes = FakeCandidateSource()
    candidate_sources(
        identify=[FakeCandidateSource(identify_results=[WAVE_ACOUSTID])], match_search=[itunes]
    )

    path = incoming()
    candidates = await matcher.gather_candidates(path)

    top = candidates[0]
    assert top.source == "acoustid+musicbrainz"
    assert top.confidence == pytest.approx(0.95)
    assert itunes.queries == ["Pixies Wave of Mutilation"]


async def test_filename_candidate_used_as_last_resort(candidate_sources, incoming):
    candidate_sources(match_search=[FakeCandidateSource(), FakeCandidateSource()])

    path = incoming("Artist Name - Cool Song (Official Video).mp3")
    candidates = await matcher.gather_candidates(path)

    assert candidates[0].source == "filename"
    assert candidates[0].title == "Cool Song"
    assert candidates[0].artist == "Artist Name"
    assert candidates[0].confidence > candidates[-1].confidence
    assert candidates[-1].source == "tags-only"


async def test_filename_not_used_when_identified(candidate_sources, incoming):
    candidate_sources(identify=[FakeCandidateSource(identify_results=[WAVE_ACOUSTID])])

    candidates = await matcher.gather_candidates(incoming("Artist Name - Cool Song.mp3"))

    assert "filename" not in {c.source for c in candidates}


async def test_filename_not_used_when_tags_present(incoming):
    path = incoming("Garbage Name That Should Be Ignored.mp3", title="Wave", artist="Pixies")
    candidates = await matcher.gather_candidates(path)

    assert "filename" not in {c.source for c in candidates}


async def test_filename_seeds_search_query_when_tags_empty(candidate_sources, incoming):
    hit = TrackCandidate(source="itunes", confidence=0.5, title="Cool Song", artist="Artist Name")
    itunes = FakeCandidateSource(search_results=[hit])
    candidate_sources(match_search=[itunes, FakeCandidateSource()])

    path = incoming("Artist Name - Cool Song (Official Video).mp3")
    candidates = await matcher.gather_candidates(path)

    assert itunes.queries == ["Artist Name Cool Song"]
    assert "filename" not in {c.source for c in candidates}
    assert candidates[0].source == "itunes"


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("Artist_-_Title.mp3", ("Artist", "Title")),
        ("Just A Title.mp3", (None, "Just A Title")),
        ("A - B - C.mp3", ("A", "B - C")),
        ("Artist - Song (Live [2020]).mp3", ("Artist", "Song")),
    ],
)
def test_parse_filename(filename, expected):
    assert matcher._parse_filename(Path(filename)) == expected


async def test_filename_candidate_outranks_tags_only_with_no_identifying_tag(incoming):
    # A stray non-identifying tag (e.g. date) shouldn't make tags-only beat a real filename guess.
    path = incoming("Artist Name - Cool Song.mp3", year=2020)
    candidates = await matcher.gather_candidates(path)

    assert candidates[0].source == "filename"


def test_dedupe_merge_appends_without_resorting_existing():
    existing = [
        matcher.TrackCandidate(
            source="tags-only", confidence=0.1, title="Old", artist="Old Artist"
        ),
    ]
    new = [
        matcher.TrackCandidate(source="itunes", confidence=0.9, title="New", artist="New Artist"),
    ]

    merged = matcher.dedupe_merge(existing, new)

    assert [c.title for c in merged] == ["Old", "New"]


def test_dedupe_merge_skips_duplicate_of_existing():
    existing = [
        matcher.TrackCandidate(
            source="tags-only", confidence=0.1, title="Wave", artist="Pixies", album="Doolittle"
        ),
    ]
    new = [
        matcher.TrackCandidate(
            source="itunes", confidence=0.5, title="Wave", artist="Pixies", album="Doolittle"
        ),
    ]

    merged = matcher.dedupe_merge(existing, new)

    assert len(merged) == 1


def test_dedupe_merge_keeps_multiple_all_blank_candidates():
    existing = [matcher.TrackCandidate(source="tags-only", confidence=0.0)]
    new = [matcher.TrackCandidate(source="tags-only", confidence=0.0)]

    merged = matcher.dedupe_merge(existing, new)

    assert len(merged) == 2


async def test_releases_with_the_same_album_title_are_not_duplicates(candidate_sources, incoming):
    # One Candidate per Release: the same song and album title, but a different year, would
    # write different tags, so both stay.
    original = WAVE_ACOUSTID.model_copy(update={"year": 1989, "track": 3})
    reissue = WAVE_ACOUSTID.model_copy(update={"year": 2014, "track": 3, "confidence": 0.94})
    candidate_sources(identify=[FakeCandidateSource(identify_results=[original, reissue])])

    candidates = await matcher.gather_candidates(incoming())

    assert [(c.source, c.year) for c in candidates[:2]] == [
        ("acoustid+musicbrainz", 1989),
        ("acoustid+musicbrainz", 2014),
    ]


def test_candidates_with_different_album_artists_are_not_duplicates():
    # The same track on its artist's album and on a compilation would write different tags.
    album = WAVE_ACOUSTID.model_copy(update={"album_artist": "Pixies"})
    compilation = WAVE_ITUNES.model_copy(update={"album_artist": "Various Artists"})

    assert len(matcher.dedupe_merge([album], [compilation])) == 2


async def test_tags_only_candidate_proposes_no_separate_artists(candidate_sources, incoming):
    # The download's own list may contradict its artist tag: only MusicBrainz names artists.
    candidate_sources(identify=[], match_search=[])

    [candidate] = await matcher.gather_candidates(
        incoming(title="We Found Love", artist="Rihanna", artists=("Someone Else",))
    )

    assert candidate.source == "tags-only"
    assert (candidate.artist, candidate.artists, candidate.album_artists) == ("Rihanna", [], [])
