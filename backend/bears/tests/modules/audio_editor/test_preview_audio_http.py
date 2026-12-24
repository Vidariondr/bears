"""The Audio editor's preview stream over HTTP: Range requests so the player can seek, and AIFF
(which browsers can't play) sent as FLAC."""

import io

import mutagen.flac
import pytest

from bears.core.library import register_file, scan_library


async def test_an_aiff_track_comes_as_flac(client, music, tone_file):
    path = tone_file("aiff", dest=music / "Pixies/Doolittle/Debaser.aiff")  # AIFF holds no tags
    await scan_library()
    track_id = await register_file(path)

    response = await client.get(f"/api/audio-editor/tracks/{track_id}/audio")

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/flac"
    flac = mutagen.flac.FLAC(io.BytesIO(response.content))
    assert flac.info.length == pytest.approx(3.0, abs=0.05)
    assert path.read_bytes()[:4] == b"FORM"  # the track itself is left as it was


async def test_a_range_request_on_an_aiff_track_reads_the_flac(client, music, tone_file):
    path = tone_file("aiff", dest=music / "Pixies/Doolittle/Debaser.aiff")
    await scan_library()
    track_id = await register_file(path)
    whole = (await client.get(f"/api/audio-editor/tracks/{track_id}/audio")).content

    response = await client.get(
        f"/api/audio-editor/tracks/{track_id}/audio", headers={"Range": "bytes=0-3"}
    )

    assert response.status_code == 206
    assert response.content == whole[:4] == b"fLaC"


async def test_audio_of_an_unknown_track_is_404(client):
    response = await client.get("/api/audio-editor/tracks/999/audio")

    assert response.status_code == 404


async def test_a_range_request_gets_just_those_bytes(client, song):
    track_id, path = await song("mp3")
    data = path.read_bytes()

    response = await client.get(
        f"/api/audio-editor/tracks/{track_id}/audio", headers={"Range": "bytes=100-199"}
    )

    assert response.status_code == 206
    assert response.headers["content-range"] == f"bytes 100-199/{len(data)}"
    assert response.content == data[100:200]
