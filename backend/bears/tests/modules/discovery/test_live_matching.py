"""Opt-in (`uv run pytest -m live`): Search's In Library rule run against real pairs, as
`docs/matching.md` asks. Each Library side is a seeded file's tags as `scripts/manual-env tags`
prints them; each Deezer side is Deezer's own entry for the same song, fetched live."""

import httpx
import pytest

from bears.core.library.same_track import match_key
from bears.core.metadata_apis import deezer
from bears.modules.discovery.in_library import LibraryIndex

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
    return LibraryIndex(
        by_mbid={}, by_name={match_key(artist, title): [(1, None)]}, formats={1: "flac"}
    )


async def _deezer_track(album_id: str, title: str) -> dict:
    try:
        album = await deezer.get_album(album_id)
    except httpx.TransportError as error:
        pytest.skip(f"Deezer unreachable: {error}")
    return next(track for track in album["tracks"]["data"] if track["title"] == title)


@pytest.mark.xfail(
    strict=True,
    reason="issue discovery-backlog 06: the Library's whole artist tag is compared with Deezer's",
)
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
