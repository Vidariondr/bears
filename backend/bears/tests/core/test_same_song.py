"""The In Library rule (`same_song`): a shared credited artist and the same title, once credits,
typography and accents are set aside. The pairs are real ones (a `test_music/` file's tags against
Deezer's entry), from discovery-backlog 06's run; `docs/matching.md` keeps the list."""

import pytest

from bears.core.library.same_song import same_song, song_name

# (Library file artist, title, Separate artists) → (Deezer artist, title).
MUST_MATCH = [
    ("Avicii; Rita Ora", "Lonely Together", None, "Avicii", "Lonely Together"),
    ("Avicii; Vargas; Lagola", "Friend of Mine", None, "Avicii", "Friend Of Mine"),
    ("Avicii; Sandro Cavazza", "Without You", None, "Avicii", "Without You"),
    ("Avicii feat. Joe Janiak", "Bad Reputation", None, "Avicii", "Bad Reputation"),
    ("2Pac, Elton John", "Ghetto Gospel", None, "2Pac", "Ghetto Gospel"),
    (
        "Arcane; Bea Miller",
        "Playground (from the series Arcane League of Legends)",
        None,
        "Bea Miller",
        "Playground (from the series Arcane League of Legends)",
    ),
    ("Alan Walker; Sophia Somajo", "Diamond Heart", None, "Sophia Somajo", "Diamond Heart"),
    ("Ashnikko; VALORANT", "Fire Again", None, "VALORANT", "Fire Again"),
    (
        "Alec Benjamin",
        "Let Me Down Slowly",
        None,
        "Alec Benjamin",
        "Let Me Down Slowly (feat. Alessia Cara)",
    ),
    ("Alex Warren", "Burning Down", None, "Alex Warren", "Burning Down (with Joe Jonas)"),
    ("2Pac", "Changes feat. Talent", None, "2Pac", "Changes"),
    (
        "2Pac",
        "California Love (original version) feat. Dr. Dre & Roger Troutman",
        None,
        "2Pac",
        "California Love (Original Version)",
    ),
    ("Aerosmith", "Cryin’", None, "Aerosmith", "Cryin'"),
    ("a‐ha", "Take On Me", None, "a-ha", "Take on Me"),
    ("André Rieu", "España Cañi", None, "André Rieu", "Espana Cani"),
    ("Aronchupa, Little Sis Nora", "I'm an Albatraoz", None, "AronChupa", "I'm an Albatraoz"),
    # A band name with a join still matches itself, and a file's Separate artists count too.
    ("Simon & Garfunkel", "The Boxer", None, "Simon & Garfunkel", "The Boxer"),
    ("Avicii x Rita", "Lonely Together", ["Avicii", "Rita Ora"], "Rita Ora", "Lonely Together"),
]

MUST_NOT_MATCH = [
    ("Avicii; Rita Ora", "Lonely Together (Acoustic)", None, "Avicii", "Lonely Together"),
    ("Rita Ora", "Lonely Together", None, "Avicii", "Lonely Together"),
    ("Joe Janiak", "Bad Reputation", None, "Avicii", "Bad Reputation"),
    ("Alan Walker", "Faded (Shuffle Remix)", None, "Alan Walker", "Faded"),
    ("Alexandra Stan", "Mr. Saxobeat", None, "Alexandra Stan", "Mr. Saxobeat (Radio Edit)"),
    (
        "Backstreet Boys",
        "Everybody",
        None,
        "Backstreet Boys",
        "Everybody (Backstreet's Back) (Radio Edit)",
    ),
    ("Alicja Majewska", "Być kobietą", None, "Alicja Majewska", "Być Kobietą (Live)"),
    ("2WEI", "Kickstart my Heart", None, "Mötley Crüe", "Kickstart My Heart"),
    (
        "Mark Ronson",
        "Uptown Funk",
        None,
        "Mark Ronson",
        "Uptown Funk (feat. Bruno Mars) (Trinidad James Remix)",
    ),
]


@pytest.mark.parametrize(
    ("artist", "title", "artists", "deezer_artist", "deezer_title"), MUST_MATCH
)
def test_the_same_song_matches(artist, title, artists, deezer_artist, deezer_title):
    assert same_song(song_name(artist, title, artists), song_name(deezer_artist, deezer_title))


@pytest.mark.parametrize(
    ("artist", "title", "artists", "deezer_artist", "deezer_title"), MUST_NOT_MATCH
)
def test_another_song_stays_apart(artist, title, artists, deezer_artist, deezer_title):
    assert not same_song(song_name(artist, title, artists), song_name(deezer_artist, deezer_title))


def test_a_song_with_no_title_matches_nothing():
    assert not same_song(song_name("Avicii", None), song_name("Avicii", None))
