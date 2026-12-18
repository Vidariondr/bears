"""The smoke check's fake Candidate sources, seen through the importer's real matching: these
are the rules its browser checks rely on (see `fake_sources.py`)."""

import pytest

from bears.core.tags import TrackTags, write_tags
from bears.modules.importer.candidate_sources import set_candidate_sources
from bears.modules.importer.matcher import gather_candidates
from bears.tests.smoke.fake_sources import BROKEN_COVER, smoke_candidate_sources

FALLBACK_SOURCES = {"tags-only", "filename"}


@pytest.fixture(autouse=True)
def fake_sources():
    set_candidate_sources(smoke_candidate_sources())
    yield
    set_candidate_sources(None)


def real_matches(candidates):
    return [c for c in candidates if c.source not in FALLBACK_SOURCES]


async def test_tagged_track_gets_a_confident_candidate_copying_its_tags(audio_file, tmp_path):
    path = audio_file("mp3", tmp_path / "Pixies - Debaser.mp3")
    write_tags(path, TrackTags(title="Debaser", artist="Pixies", album="Doolittle", track=1))

    best = (await gather_candidates(path))[0]

    assert best.source not in FALLBACK_SOURCES
    assert best.confidence >= 0.9
    assert (best.title, best.artist, best.album, best.album_artist, best.track) == (
        "Debaser",
        "Pixies",
        "Doolittle",
        "Pixies",
        1,
    )


async def test_junk_filename_gets_a_weak_candidate_named_after_the_search(audio_file, tmp_path):
    path = audio_file("mp3", tmp_path / "Some Artist - Untitled Song (Official Video) [HD].mp3")

    best = (await gather_candidates(path))[0]

    assert best.source not in FALLBACK_SOURCES
    assert best.confidence < 0.5
    assert best.title == "Some Artist Untitled Song"


async def test_manual_search_returns_the_same_fixed_results_for_any_text():
    async def manual_search(query):
        results = []
        for source in smoke_candidate_sources().manual_search:
            results.extend(await source.search(query, 10))
        return [(c.title, c.artist, c.album) for c in results]

    expected = [
        ("Searched Song", "Search Result Band feat. Guest Singer", "Results Album"),
        ("Another Searched Song", "Search Result Band", "Results Album"),
    ]
    assert await manual_search("anything at all") == expected
    assert await manual_search("voice memo") == expected


async def test_voice_memo_gets_no_match(audio_file, tmp_path):
    path = audio_file("mp3", tmp_path / "voice memo 0042.mp3")

    assert real_matches(await gather_candidates(path)) == []


async def test_manual_search_for_no_art_gets_one_candidate_whose_cover_fails_to_load():
    results = []
    for source in smoke_candidate_sources().manual_search:
        results.extend(await source.search("Something with no art", 10))

    assert [(c.title, c.cover_url) for c in results] == [("Coverless Song", BROKEN_COVER)]
