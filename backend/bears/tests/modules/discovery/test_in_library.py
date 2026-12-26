"""`LibraryIndex.match` when a Playlist track and a Library file name different recordings: the
name rule decides, but only when their lengths agree within 3 s (discovery-backlog 01). The real
pair is the user's "Without You": the file's clean take against ListenBrainz's explicit one."""

import pytest

from bears.modules.discovery.in_library import IndexedTrack, LibraryIndex

CLEAN = "5e4fa98a-1303-4ed6-b751-4952ba24f190"
EXPLICIT = "079ee901-df42-4b44-b32d-7973bad674c3"


def _library(*, artist="Avicii; Sandro Cavazza", title="Without You", length=182.0):
    return LibraryIndex.of([IndexedTrack(1, CLEAN, artist, None, title, "flac", length)])


def test_another_recording_of_the_same_song_and_length_is_in_library():
    assert _library().match(EXPLICIT, "Avicii feat. Sandro Cavazza", "Without You", 181.673) == 1


@pytest.mark.parametrize("duration", [186, None])
def test_another_recording_over_3_s_apart_or_of_unknown_length_is_not(duration):
    assert (
        _library().match(EXPLICIT, "Avicii feat. Sandro Cavazza", "Without You", duration) is None
    )


def test_another_recording_is_not_in_library_when_the_file_has_no_length():
    library = _library(length=None)
    assert library.match(EXPLICIT, "Avicii feat. Sandro Cavazza", "Without You", 181.673) is None


def test_another_recording_with_another_title_is_not():
    assert _library().match(EXPLICIT, "Avicii", "Without You (Otto Knows Remix)", 213) is None
    # Even at the file's own length: the title decides first.
    assert _library().match(EXPLICIT, "Avicii", "Without You (Otto Knows Remix)", 182) is None


def test_another_recording_by_another_artist_is_not():
    assert _library().match(EXPLICIT, "Usher", "Without You", 182) is None


def test_the_same_recording_matches_whatever_the_names_and_length():
    assert _library().match(CLEAN, "Someone Else", "Another Title", None) == 1


@pytest.mark.parametrize(("duration", "found"), [(185.0, 1), (179.0, 1), (185.1, None)])
def test_lengths_3_s_apart_match_and_3_1_s_apart_do_not(duration, found):
    assert _library().match(EXPLICIT, "Avicii", "Without You", duration) == found


def test_without_a_recording_mbid_on_either_side_the_name_alone_decides():
    no_mbid = LibraryIndex.of(
        [IndexedTrack(1, None, "Avicii; Sandro Cavazza", None, "Without You", "flac", None)]
    )
    assert no_mbid.match(EXPLICIT, "Avicii", "Without You", None) == 1
    assert _library(length=None).match(None, "Avicii", "Without You", None) == 1
