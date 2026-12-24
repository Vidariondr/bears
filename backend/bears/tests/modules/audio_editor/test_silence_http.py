"""Trim silence's suggestion over HTTP: where a track's audio actually begins and ends."""

import subprocess

import pytest

from bears.core.library import register_file, scan_library
from bears.core.tags import TrackTags, write_tags


@pytest.fixture
def padded_song(music):
    """A 2-second tone with 1 s of silence before and after it (4 s in all), in the Library."""

    async def _make(ext: str = "flac"):
        path = music / f"Pixies/Doolittle/Silence.{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-loglevel", "error", "-nostdin", "-y",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-af", "adelay=1000:all=1,apad=pad_dur=1", "-map_metadata", "-1", str(path),
            ],
            check=True,
        )  # fmt: skip
        write_tags(path, TrackTags(title="Silence", artist="Pixies", album="Doolittle"))
        await scan_library()
        return await register_file(path)

    return _make


async def _silence(client, track_id: int) -> dict:
    response = await client.get(f"/api/audio-editor/tracks/{track_id}/silence")
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("ext", ["flac", "mp3"])
async def test_silence_at_both_ends_gives_cut_points_just_outside_the_tone(
    client, padded_song, ext
):
    track_id = await padded_song(ext)

    body = await _silence(client, track_id)

    # The tone runs from 1 s to 3 s; each cut point is padded 0.05 s into the silence.
    assert body["start"] == pytest.approx(0.95, abs=0.02)
    assert body["end"] == pytest.approx(3.05, abs=0.02)


@pytest.mark.parametrize("ext", ["flac", "mp3"])
async def test_a_tone_without_silence_gives_exactly_the_whole_track(client, song, ext):
    track_id, _ = await song(ext)
    length = (await client.get(f"/api/audio-editor/tracks/{track_id}")).json()["length"]

    body = await _silence(client, track_id)

    # Exactly the track's length, so the editor can tell there's nothing to cut.
    assert body == {"start": 0.0, "end": length}


async def test_silence_of_an_unknown_track_is_404(client):
    response = await client.get("/api/audio-editor/tracks/999/silence")

    assert response.status_code == 404
