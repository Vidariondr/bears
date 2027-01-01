"""The album grouping, the folder layout and the PID check name a file's album artist the same
way, Navidrome's (`album_artist_name`, docs/navidrome-pid.md "Album artist")."""

from dataclasses import replace
from pathlib import Path

import pytest

from bears.core.library import album_key, album_key_of
from bears.core.library_layout import layout_tags
from bears.core.tags import TrackTags, retag_pid_impact

SOUVLAKI = TrackTags(title="Alison", album="Souvlaki")

# Each tag set, with the album artist Navidrome gives it.
TAG_SETS = {
    "album artist set": (
        replace(
            SOUVLAKI,
            album_artist="Slowdive",
            album_artists=("Neil Halstead", "Rachel Goswell"),
            artist="Neil Halstead feat. Rachel Goswell",
        ),
        "Slowdive",
    ),
    "only Separate album artists": (
        replace(SOUVLAKI, album_artists=("Neil Halstead", "Rachel Goswell"), artist="Slowdive"),
        "Neil Halstead • Rachel Goswell",
    ),
    "only track artist": (
        replace(SOUVLAKI, artist="Slowdive feat. Neil Halstead"),
        "Slowdive",
    ),
    "none": (SOUVLAKI, None),
}

# Edits that may or may not change the album artist, depending on the tag set.
EDITS = {
    "album artist": {"album_artist": "Mojave 3"},
    "Separate album artists": {"album_artists": ("Mojave 3",)},
    "artist, first name": {"artist": "Mojave 3 feat. Neil Halstead"},
    "artist, second name": {"artist": "Slowdive feat. Rachel Goswell"},
    "Separate artists": {"artists": ("Mojave 3", "Neil Halstead")},
}


@pytest.mark.parametrize("name", TAG_SETS)
def test_grouping_and_layout_name_the_same_album_artist(name):
    tags, expected = TAG_SETS[name]
    assert album_key_of(tags) == album_key(None, expected, "Souvlaki", None)
    assert layout_tags(tags.as_dict(), Path("x.flac"))["album_artist"] == (
        expected or "Unknown Artist"
    )


@pytest.mark.parametrize("edit", EDITS)
@pytest.mark.parametrize("name", TAG_SETS)
def test_an_edit_that_regroups_the_album_is_an_album_pid_change(name, edit):
    tags, _ = TAG_SETS[name]
    edited = replace(tags, **EDITS[edit])
    regroups = album_key_of(edited) != album_key_of(tags)
    pid_changes = retag_pid_impact(tags, edited).album.changes
    assert pid_changes or not regroups
    if regroups:
        # The layout follows the album to its new album artist too.
        assert (
            layout_tags(edited.as_dict(), Path("x.flac"))["album_artist"]
            != layout_tags(tags.as_dict(), Path("x.flac"))["album_artist"]
        )


@pytest.mark.parametrize(
    ("name", "edit"),
    [
        ("album artist set", "Separate album artists"),
        ("album artist set", "artist, first name"),
        ("only Separate album artists", "artist, first name"),
        ("album artist set", "Separate artists"),
    ],
)
def test_an_edit_navidrome_ignores_for_the_album_artist_is_no_album_pid_change(name, edit):
    tags, _ = TAG_SETS[name]
    edited = replace(tags, **EDITS[edit])
    assert album_key_of(edited) == album_key_of(tags)
    assert not retag_pid_impact(tags, edited).album.changes


def test_filling_in_the_album_artist_navidrome_falls_back_to_is_no_pid_change():
    """Issue 32: Replace filled in an album artist equal to the single track artist, which
    Navidrome already used for the album. (An artist tag Bears has to split, "A feat. B", still
    prompts: `_album_artist_view` keeps the whole tag then.)"""
    tags = replace(SOUVLAKI, artist="Slowdive")
    impact = retag_pid_impact(tags, replace(tags, album_artist="Slowdive"))
    assert not impact.album.changes
    assert not impact.track.changes
