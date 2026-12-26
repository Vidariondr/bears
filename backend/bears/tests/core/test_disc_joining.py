"""The disc a track gets when it joins a Library album without a Release track to place it
(issue 35's rule, shared by the Library's Move to album and the importer's Accept, issue 39):
a one-disc album's disc is taken over (a blank counting as disc 1), a multi-disc album keeps the
track's own, warning when that is blank."""

import pytest

from bears.core.library import disc_joining

WARNING = (
    "“Square Wave” has no disc number, so Navidrome will show it as Disc 0 in “Waveforms”. "
    "Set one in the track's Disc field after the move."
)


@pytest.mark.parametrize(
    ("album_discs", "own", "disc"),
    [
        ([None, None], 1, None),
        ([1, 1], None, 1),
        ([None, 1], None, 1),
        ([1], 2, 1),
        ([2, 3], 2, 2),
        ([], 2, 2),
    ],
    ids=[
        "all-blank album, disc 1",
        "all-disc-1 album, blank",
        "blank and disc 1 are one disc",
        "one-disc album, disc 2",
        "two-disc album, disc 2",
        "an empty album keeps the track's own",
    ],
)
def test_the_disc_the_track_joins_with(album_discs, own, disc):
    joined = disc_joining(album_discs, own, title="Square Wave", album="Waveforms")

    assert (joined.disc, joined.warning) == (disc, None)


def test_into_a_two_disc_album_a_blank_disc_stays_blank_with_a_warning():
    joined = disc_joining([1, 2], None, title="Square Wave", album="Waveforms")

    assert (joined.disc, joined.warning) == (None, WARNING)
