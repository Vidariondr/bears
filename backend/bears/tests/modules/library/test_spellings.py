"""Spelled two ways: which artist names are one artist spelled differently."""

import pytest

from bears.modules.library.spellings import spelling_key


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("All-4-One", "All‐4‐One"),
        ("Anne-Marie", "Anne‐Marie"),
        ("Alter", "Alter_"),
        ("AronChupa", "Aronchupa"),
        ("Sigur Rós", "Sigur Ros"),
        ("Jay‒Z", "Jay−Z"),
        ("Florence  + the Machine", "Florence + The Machine"),
    ],
)
def test_spellings_of_one_artist_share_a_key(a, b):
    assert spelling_key(a) == spelling_key(b)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Alter", "Alter Bridge"),
        ("The Chromatics", "Chromatics"),
        ("Alan Walker", "Alan Walker & Sasha Alex Sloan"),
        ("2WEI", "2WEI, Ali Christenhusz & Edda Hayes"),
        ("AronChupa", "AronChupa & Little Sis Nora"),
    ],
)
def test_other_artists_have_other_keys(a, b):
    assert spelling_key(a) != spelling_key(b)


def test_a_name_of_punctuation_only_keeps_its_characters():
    assert spelling_key("!!!") != spelling_key("...")
