"""The preview's title rule (`best_preview`): a bracketed featured-artist credit is set aside on
both sides, other groups stay. Deezer-shaped results from `GET /search/track` on 2026-12-25
(`docs/matching.md`, Discovery preview)."""

import pytest

from bears.modules.discovery.preview import best_preview


def _result(artist: str, title: str, duration: int, title_short=None, title_version="") -> dict:
    return {
        "title": title,
        "title_short": title_short or title,
        "title_version": title_version,
        "artist": {"name": artist},
        "duration": duration,
        "preview": f"https://cdn.example/{title}.mp3",
    }


MATCHES = [
    ("Usher", "Yeah!", 250, _result("USHER", "Yeah! (feat. Lil Jon & Ludacris)", 250)),
    (
        "Mark Ronson feat. Bruno Mars",
        "Uptown Funk",
        270,
        _result("Mark Ronson", "Uptown Funk (feat. Bruno Mars)", 270),
    ),
    (
        "Ed Sheeran & Justin Bieber",
        "I Don't Care",
        219,
        _result("Ed Sheeran", "I Don't Care (with Justin Bieber)", 219),
    ),
    (
        "Mark Ronson",
        "Uptown Funk (feat. Bruno Mars)",
        270,
        _result("Mark Ronson", "Uptown Funk (feat. Bruno Mars)", 270),
    ),
    (
        "Mark Ronson",
        "Uptown Funk (feat. Bruno Mars)",
        270,
        _result("Mark Ronson", "Uptown Funk", 270),
    ),
]

NEAR_MISSES = [
    (
        "Mark Ronson",
        "Uptown Funk",
        265,
        _result(
            "Mark Ronson",
            "Uptown Funk (feat. Bruno Mars) (Trinidad James Remix)",
            262,
            title_short="Uptown Funk (feat. Bruno Mars)",
            title_version="(Trinidad James Remix)",
        ),
    ),
    (
        "Lil Nas X",
        "Old Town Road",
        157,
        _result(
            "Lil Nas X",
            "Old Town Road (feat. Billy Ray Cyrus) (Remix)",
            157,
            title_short="Old Town Road (feat. Billy Ray Cyrus)",
            title_version="(Remix)",
        ),
    ),
    (
        "Ed Sheeran",
        "I Don't Care",
        238,
        _result(
            "Ed Sheeran",
            "I Don't Care (Acoustic)",
            238,
            title_short="I Don't Care",
            title_version="(Acoustic)",
        ),
    ),
    (
        "Avicii",
        "Lonely Together",
        180,
        _result(
            "Avicii",
            "Lonely Together (Alan Walker Remix)",
            180,
            title_short="Lonely Together",
            title_version="(Alan Walker Remix)",
        ),
    ),
    (
        "Drake",
        "One Dance",
        170,
        _result(
            "Michael Williams",
            "One Dance (Reprise Drake Feat. Kyla & Wizkid)",
            170,
            title_short="One Dance",
            title_version="(Reprise Drake Feat. Kyla & Wizkid)",
        ),
    ),
    (
        "Drake",
        "One Dance",
        170,
        _result("Drake", "One Dance (Reprise Drake Feat. Kyla & Wizkid)", 170),
    ),
    (
        "League of Legends feat. Mako",
        "Piercing Light (Mako remix)",
        200,
        _result("League of Legends", "Piercing Light", 200),
    ),
]


@pytest.mark.parametrize(("artist", "title", "duration", "result"), MATCHES)
def test_a_featured_artist_credit_in_either_title_is_set_aside(artist, title, duration, result):
    assert best_preview([result], artist, title, duration) == result["preview"]


@pytest.mark.parametrize(("artist", "title", "duration", "result"), NEAR_MISSES)
def test_another_version_of_the_song_is_not_its_preview(artist, title, duration, result):
    assert best_preview([result], artist, title, duration) is None
