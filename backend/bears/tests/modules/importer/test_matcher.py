from pathlib import Path

import pytest

from bears.modules.importer import matcher


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(matcher.settings, "library_dir", tmp_path)
    monkeypatch.setattr(matcher.settings, "acoustid_api_key", "")


async def _empty_itunes(_query: str) -> dict:
    return {"results": []}


async def _empty_deezer(_query: str) -> dict:
    return {"data": []}


async def test_tags_only_fallback_when_everything_else_fails(monkeypatch):
    monkeypatch.setattr(
        matcher,
        "read_existing_tags",
        lambda path: {"title": "Wave", "artist": "Pixies", "album": "Doolittle"},
    )

    async def _raise(_query: str) -> dict:
        raise RuntimeError("network down")

    monkeypatch.setattr(matcher.itunes_api, "search", _raise)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _raise)

    candidates = await matcher.gather_candidates(Path("/does/not/matter.mp3"))

    assert len(candidates) == 1
    assert candidates[0].source == "tags-only"
    assert candidates[0].title == "Wave"


async def test_text_search_candidates_rank_above_tags_only(monkeypatch):
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {"title": "Wave", "artist": "Pixies"})

    async def _itunes_search(_query: str) -> dict:
        return {
            "results": [
                {
                    "trackName": "Wave of Mutilation",
                    "artistName": "Pixies",
                    "collectionName": "Doolittle",
                    "trackNumber": 3,
                    "discNumber": 1,
                    "releaseDate": "1989-04-17T00:00:00Z",
                    "artworkUrl100": "https://example/100x100bb.jpg",
                }
            ]
        }

    monkeypatch.setattr(matcher.itunes_api, "search", _itunes_search)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    candidates = await matcher.gather_candidates(Path("/does/not/matter.mp3"))

    assert candidates[0].source == "itunes"
    assert candidates[-1].source == "tags-only"
    assert candidates[0].confidence >= candidates[-1].confidence
    assert candidates[0].cover_url == "https://example/100x100bb.jpg"


async def test_deezer_candidate_includes_cover_url(monkeypatch):
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {"title": "Wave", "artist": "Pixies"})
    monkeypatch.setattr(matcher.itunes_api, "search", _empty_itunes)

    async def _deezer_search(_query: str) -> dict:
        return {
            "data": [
                {
                    "title": "Wave of Mutilation",
                    "artist": {"name": "Pixies"},
                    "album": {"title": "Doolittle", "cover_medium": "https://example/cover.jpg"},
                }
            ]
        }

    monkeypatch.setattr(matcher.deezer_api, "search_track", _deezer_search)

    candidates = await matcher.gather_candidates(Path("/does/not/matter.mp3"))

    assert candidates[0].source == "deezer"
    assert candidates[0].cover_url == "https://example/cover.jpg"


async def test_dedupe_collapses_identical_itunes_and_deezer_matches(monkeypatch):
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {"title": "Wave", "artist": "Pixies"})

    async def _itunes_search(_query: str) -> dict:
        return {
            "results": [
                {"trackName": "Wave of Mutilation", "artistName": "Pixies", "collectionName": "Doolittle"}
            ]
        }

    async def _deezer_search(_query: str) -> dict:
        return {
            "data": [
                {"title": "Wave of Mutilation", "artist": {"name": "Pixies"}, "album": {"title": "Doolittle"}}
            ]
        }

    monkeypatch.setattr(matcher.itunes_api, "search", _itunes_search)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _deezer_search)

    candidates = await matcher.gather_candidates(Path("/does/not/matter.mp3"))

    # itunes + deezer agree exactly -> deduped to one, plus the tags-only fallback = 2 total
    assert len(candidates) == 2


async def test_acoustid_candidate_used_when_key_configured(monkeypatch):
    monkeypatch.setattr(matcher.settings, "acoustid_api_key", "testkey")
    monkeypatch.setattr(matcher, "_fingerprint_file", lambda path: (180, "fake-fingerprint"))
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {})

    async def _lookup_fingerprint(_fingerprint: str, _duration: int) -> dict:
        return {
            "results": [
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
                }
            ]
        }

    async def _lookup_recording(_mbid: str) -> dict:
        return {"releases": [{"id": "mb-album-1", "title": "Doolittle"}]}

    monkeypatch.setattr(matcher.acoustid_api, "lookup_fingerprint", _lookup_fingerprint)
    monkeypatch.setattr(matcher.musicbrainz_api, "lookup_recording", _lookup_recording)
    monkeypatch.setattr(matcher.itunes_api, "search", _empty_itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    candidates = await matcher.gather_candidates(Path("/does/not/matter.mp3"))

    top = candidates[0]
    assert top.source == "acoustid+musicbrainz"
    assert top.confidence == pytest.approx(0.95)
    assert top.musicbrainz_trackid == "mb-track-1"
    assert top.musicbrainz_albumid == "mb-album-1"


async def test_album_fit_detected_when_library_folder_already_exists(monkeypatch, tmp_path):
    album_dir = tmp_path / "Pixies" / "Doolittle"
    album_dir.mkdir(parents=True)
    (album_dir / "01 - Debaser.flac").write_bytes(b"fake")
    (album_dir / "02 - Tame.flac").write_bytes(b"fake")

    monkeypatch.setattr(
        matcher,
        "read_existing_tags",
        lambda path: {"title": "Wave", "artist": "Pixies", "album": "Doolittle", "albumartist": "Pixies"},
    )
    monkeypatch.setattr(matcher.itunes_api, "search", _empty_itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    candidates = await matcher.gather_candidates(Path("/does/not/matter.mp3"))

    assert len(candidates) == 1
    assert candidates[0].fits_existing_album is True
    assert candidates[0].existing_album_track_count == 2


def test_check_album_fit_false_when_no_matching_folder(tmp_path):
    fits, count = matcher.check_album_fit(tmp_path, "Nobody", "Nothing")
    assert fits is False
    assert count is None


async def test_filename_candidate_used_as_last_resort(monkeypatch):
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {})
    monkeypatch.setattr(matcher.itunes_api, "search", _empty_itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    path = Path("Artist Name - Cool Song (Official Video).mp3")
    candidates = await matcher.gather_candidates(path)

    assert candidates[0].source == "filename"
    assert candidates[0].title == "Cool Song"
    assert candidates[0].artist == "Artist Name"
    assert candidates[0].confidence > candidates[-1].confidence
    assert candidates[-1].source == "tags-only"


async def test_filename_not_used_when_tags_present(monkeypatch):
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {"title": "Wave", "artist": "Pixies"})
    monkeypatch.setattr(matcher.itunes_api, "search", _empty_itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    path = Path("Garbage Name That Should Be Ignored.mp3")
    candidates = await matcher.gather_candidates(path)

    assert "filename" not in {c.source for c in candidates}


async def test_filename_seeds_search_query_when_tags_empty(monkeypatch):
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {})
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    seen_queries: list[str] = []

    async def _itunes_search(query: str) -> dict:
        seen_queries.append(query)
        return {"results": [{"trackName": "Cool Song", "artistName": "Artist Name"}]}

    monkeypatch.setattr(matcher.itunes_api, "search", _itunes_search)

    path = Path("Artist Name - Cool Song (Official Video).mp3")
    candidates = await matcher.gather_candidates(path)

    assert seen_queries == ["Artist Name Cool Song"]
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


async def test_filename_candidate_outranks_tags_only_with_no_identifying_tag(monkeypatch):
    # A stray non-identifying tag (e.g. date) shouldn't make tags-only beat a real filename guess.
    monkeypatch.setattr(matcher, "read_existing_tags", lambda path: {"date": "2020"})
    monkeypatch.setattr(matcher.itunes_api, "search", _empty_itunes)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    path = Path("Artist Name - Cool Song.mp3")
    candidates = await matcher.gather_candidates(path)

    assert candidates[0].source == "filename"


async def test_search_itunes_candidates_returns_multiple_ranked_results(monkeypatch):
    async def _itunes_search(_query: str) -> dict:
        return {
            "results": [
                {"trackName": "Wave of Mutilation", "artistName": "Pixies"},
                {"trackName": "Wave of Mutilation (UK Surf)", "artistName": "Pixies"},
            ]
        }

    monkeypatch.setattr(matcher.itunes_api, "search", _itunes_search)

    candidates = await matcher.search_itunes_candidates("wave of mutilation")

    assert [c.title for c in candidates] == ["Wave of Mutilation", "Wave of Mutilation (UK Surf)"]
    assert candidates[0].confidence > candidates[1].confidence
    assert all(c.source == "itunes" for c in candidates)


async def test_search_itunes_candidates_empty_on_provider_failure(monkeypatch):
    async def _raise(_query: str) -> dict:
        raise RuntimeError("network down")

    monkeypatch.setattr(matcher.itunes_api, "search", _raise)

    assert await matcher.search_itunes_candidates("whatever") == []


async def test_search_deezer_candidates_returns_multiple_results(monkeypatch):
    async def _deezer_search(_query: str) -> dict:
        return {
            "data": [
                {"title": "Wave of Mutilation", "artist": {"name": "Pixies"}, "album": {"title": "Doolittle"}},
                {"title": "Wave of Mutilation (Live)", "artist": {"name": "Pixies"}, "album": {}},
            ]
        }

    monkeypatch.setattr(matcher.deezer_api, "search_track", _deezer_search)

    candidates = await matcher.search_deezer_candidates("wave of mutilation")

    assert len(candidates) == 2
    assert all(c.source == "deezer" for c in candidates)


async def test_search_deezer_candidates_empty_on_provider_failure(monkeypatch):
    async def _raise(_query: str) -> dict:
        raise RuntimeError("network down")

    monkeypatch.setattr(matcher.deezer_api, "search_track", _raise)

    assert await matcher.search_deezer_candidates("whatever") == []


async def test_search_musicbrainz_candidates_maps_score_and_fields(monkeypatch):
    async def _search_recordings(_query: str, _limit: int) -> dict:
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

    monkeypatch.setattr(matcher.musicbrainz_api, "search_recordings", _search_recordings)

    candidates = await matcher.search_musicbrainz_candidates("wave of mutilation")

    assert len(candidates) == 1
    top = candidates[0]
    assert top.source == "musicbrainz"
    assert top.confidence == pytest.approx(0.95)
    assert top.artist == "Pixies"
    assert top.album == "Doolittle"
    assert top.musicbrainz_trackid == "mb-track-1"
    assert top.musicbrainz_albumid == "mb-album-1"


async def test_search_musicbrainz_candidates_empty_on_provider_failure(monkeypatch):
    async def _raise(_query: str, _limit: int) -> dict:
        raise RuntimeError("network down")

    monkeypatch.setattr(matcher.musicbrainz_api, "search_recordings", _raise)

    assert await matcher.search_musicbrainz_candidates("whatever") == []


def test_dedupe_merge_appends_without_resorting_existing():
    existing = [
        matcher.TrackCandidate(source="tags-only", confidence=0.1, title="Old", artist="Old Artist"),
    ]
    new = [
        matcher.TrackCandidate(source="itunes", confidence=0.9, title="New", artist="New Artist"),
    ]

    merged = matcher.dedupe_merge(existing, new)

    assert [c.title for c in merged] == ["Old", "New"]


def test_dedupe_merge_skips_duplicate_of_existing():
    existing = [
        matcher.TrackCandidate(source="tags-only", confidence=0.1, title="Wave", artist="Pixies", album="Doolittle"),
    ]
    new = [
        matcher.TrackCandidate(source="itunes", confidence=0.5, title="Wave", artist="Pixies", album="Doolittle"),
    ]

    merged = matcher.dedupe_merge(existing, new)

    assert len(merged) == 1


def test_dedupe_merge_keeps_multiple_all_blank_candidates():
    existing = [matcher.TrackCandidate(source="tags-only", confidence=0.0)]
    new = [matcher.TrackCandidate(source="tags-only", confidence=0.0)]

    merged = matcher.dedupe_merge(existing, new)

    assert len(merged) == 2
