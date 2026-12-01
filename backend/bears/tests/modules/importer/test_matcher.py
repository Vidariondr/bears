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
                }
            ]
        }

    monkeypatch.setattr(matcher.itunes_api, "search", _itunes_search)
    monkeypatch.setattr(matcher.deezer_api, "search_track", _empty_deezer)

    candidates = await matcher.gather_candidates(Path("/does/not/matter.mp3"))

    assert candidates[0].source == "itunes"
    assert candidates[-1].source == "tags-only"
    assert candidates[0].confidence >= candidates[-1].confidence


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
