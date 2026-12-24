"""Opening a Library track in the Audio editor over HTTP: what the header shows, whether it can
be edited (not while it has a Pending move), and the whole-track waveform's peaks."""

from array import array

import pytest

from bears.core.library_edits import Edit, FileChange, apply
from bears.core.tags import TrackTags


async def test_opening_an_editable_track_shows_what_it_is(client, song):
    track_id, _ = await song("flac")

    response = await client.get(f"/api/audio-editor/tracks/{track_id}")

    assert response.status_code == 200
    body = response.json()
    assert (body["title"], body["artist"], body["format"]) == ("Debaser", "Pixies", "flac")
    assert (body["sample_rate"], body["channels"]) == (44100, 1)
    assert body["length"] == pytest.approx(3.0, abs=0.05)
    assert body["bitrate"] > 0
    assert (body["editable"], body["reason"]) == (True, None)


async def test_an_unknown_track_is_404(client):
    response = await client.get("/api/audio-editor/tracks/999")

    assert response.status_code == 404


async def test_a_track_with_a_pending_move_isnt_editable_and_says_why(client, song, navidrome):
    track_id, _ = await song("mp3")
    navidrome.scanning = True
    retitle = FileChange(track_id, TrackTags(title="Debaser (Live)"), relayout=True)
    await apply(Edit("Edit track", (retitle,)))

    body = (await client.get(f"/api/audio-editor/tracks/{track_id}")).json()

    assert body["editable"] is False
    assert body["reason"] == "Waiting for Navidrome to rescan"


async def _peaks(client, track_id: int) -> list[int]:
    response = await client.get(f"/api/audio-editor/tracks/{track_id}/peaks")
    assert response.status_code == 200
    return list(array("b", response.content))


async def test_peaks_come_at_100_pairs_per_second_of_audio(client, song):
    track_id, _ = await song("mp3")

    values = await _peaks(client, track_id)

    assert len(values) % 2 == 0
    assert len(values) // 2 == pytest.approx(300, abs=5)  # a 3-second tone
    mins, maxes = values[0::2], values[1::2]
    assert all(lo <= hi for lo, hi in zip(mins, maxes, strict=True))


async def test_a_louder_track_has_larger_peaks(client, song):
    quiet_id, _ = await song("flac", volume=0.1, title="Quiet")
    loud_id, _ = await song("flac", volume=0.8, title="Loud")

    quiet, loud = await _peaks(client, quiet_id), await _peaks(client, loud_id)

    assert max(loud) > 3 * max(quiet)
    assert min(loud) < 3 * min(quiet) < 0


async def test_peaks_of_an_unknown_track_are_404(client):
    response = await client.get("/api/audio-editor/tracks/999/peaks")

    assert response.status_code == 404


async def test_peaks_of_a_file_that_cant_be_decoded_say_so_in_plain_words(client, song):
    track_id, path = await song("flac")
    path.write_bytes(b"fLaC" + b"not audio" * 100)

    response = await client.get(f"/api/audio-editor/tracks/{track_id}/peaks")

    assert response.status_code == 500
    assert response.json()["detail"] == "Couldn't read the track's audio."
