"""Opt-in (`uv run pytest -m live`): Search's In Library rule and the preview's title rule run
against real pairs, as `docs/matching.md` asks. Each Library side is a seeded file's tags as
`scripts/manual-env tags` prints them; each Deezer side is Deezer's own entry for the same song,
fetched live."""

import httpx
import pytest

from bears.core.metadata_apis import deezer
from bears.modules.discovery.in_library import IndexedTrack, LibraryIndex
from bears.modules.discovery.preview import best_preview

pytestmark = pytest.mark.live

# Deezer albums: AVĪCI (01) and TIM, as `GET /album/{id}` lists them.
AVICI_01 = "46092912"
TIM = "95920312"

# (Deezer album, Deezer track title, the seeded Library file's artist and title tags).
SAME_SONG = [
    (AVICI_01, "Lonely Together", "Avicii; Rita Ora", "Lonely Together"),
    (AVICI_01, "Friend Of Mine", "Avicii; Vargas; Lagola", "Friend of Mine"),
    (AVICI_01, "Without You", "Avicii; Sandro Cavazza", "Without You"),
    (TIM, "Bad Reputation", "Avicii feat. Joe Janiak", "Bad Reputation"),
]

# The same Deezer tracks against Library files that are another song: these never match.
NOT_THE_SAME_SONG = [
    (AVICI_01, "Lonely Together", "Avicii; Rita Ora", "Lonely Together (Acoustic)"),
    (AVICI_01, "Lonely Together", "Rita Ora", "Lonely Together"),
    (TIM, "Bad Reputation", "Joe Janiak", "Bad Reputation"),
]


def _library(artist: str, title: str) -> LibraryIndex:
    return LibraryIndex.of([IndexedTrack(1, None, artist, None, title, "flac")])


async def _deezer_track(album_id: str, title: str) -> dict:
    try:
        album = await deezer.get_album(album_id)
    except httpx.TransportError as error:
        pytest.skip(f"Deezer unreachable: {error}")
    return next(track for track in album["tracks"]["data"] if track["title"] == title)


@pytest.mark.parametrize(("album_id", "deezer_title", "artist", "title"), SAME_SONG)
async def test_an_owned_song_credited_to_several_artists_is_in_library(
    album_id, deezer_title, artist, title
):
    track = await _deezer_track(album_id, deezer_title)
    assert _library(artist, title).match(None, track["artist"]["name"], track["title"]) == 1


@pytest.mark.parametrize(("album_id", "deezer_title", "artist", "title"), NOT_THE_SAME_SONG)
async def test_another_song_is_not_in_library(album_id, deezer_title, artist, title):
    track = await _deezer_track(album_id, deezer_title)
    assert _library(artist, title).match(None, track["artist"]["name"], track["title"]) is None


async def test_a_preview_is_found_when_deezers_title_carries_the_featured_artists():
    """Deezer has "Yeah!" only as "Yeah! (feat. Lil Jon & Ludacris)" (discovery-backlog 02)."""
    try:
        body = await deezer.search_track("Usher Yeah!")
    except httpx.TransportError as error:
        pytest.skip(f"Deezer unreachable: {error}")
    assert best_preview(body.get("data") or [], "Usher", "Yeah!", 250)
