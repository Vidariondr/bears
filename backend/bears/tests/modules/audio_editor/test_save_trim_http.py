"""Saving a Trim of a lossless track over HTTP, with real ffmpeg: the cut and fades rendered in
the same format and quality, every tag and picture kept, track gain measured again, swapped in
as an undoable edit. And the cuts it refuses."""

import json
import subprocess
from pathlib import Path

import mutagen
import pytest
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TIT2, TPE1, TXXX, USLT
from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm

from bears.core.library import register_file, scan_library
from bears.core.library_edits import Edit, FileChange, apply, list_history
from bears.core.replaygain import TrackGain, write_track_gain
from bears.core.tags import TrackTags, write_tags

# How each lossless format is generated: a 4 s stereo tone at a sample rate and bit depth other
# than ffmpeg's defaults, so a render that falls back to defaults shows.
_FORMATS = {
    "flac": ["-c:a", "flac", "-sample_fmt", "s32", "-bits_per_raw_sample", "24"],
    "wav": ["-c:a", "pcm_s24le"],
    "aiff": ["-c:a", "pcm_s16be"],
    "m4a": ["-c:a", "alac", "-sample_fmt", "s32p", "-bits_per_raw_sample", "24"],
}
_LENGTH = 4.0
_COVER = b"\x89PNG\r\n\x1a\n" + b"cover" * 20


def _probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_streams", "-show_format",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    data = json.loads(out)
    stream = data["streams"][0]
    return {
        "codec": stream["codec_name"],
        "sample_rate": stream["sample_rate"],
        "channels": stream["channels"],
        "sample_fmt": stream["sample_fmt"],
        "bits": stream.get("bits_per_raw_sample") or stream.get("bits_per_sample"),
        "length": float(data["format"]["duration"]),
    }


def _make_tone(ext: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-nostdin", "-y",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={_LENGTH}:sample_rate=48000",
         "-ac", "2", *_FORMATS[ext], "-map_metadata", "-1", str(dest)],
        check=True,
    )  # fmt: skip


def _tag(path: Path, ext: str) -> None:
    """Bears' fields, a non-Bears field (lyrics and a custom one), the Embedded cover and an
    album gain, each in the format's own tag container."""
    if ext in ("flac", "m4a"):
        write_tags(path, TrackTags(title="Debaser", artist="Pixies", album="Doolittle",
                                   year=1989, musicbrainz_releasetrackid="rt-1"))  # fmt: skip
    audio = mutagen.File(path)
    if audio.tags is None:
        audio.add_tags()
    if isinstance(audio, FLAC):
        audio["LYRICS"] = "Got me a movie"
        audio["MOOD"] = "Loud"
        audio["REPLAYGAIN_ALBUM_GAIN"] = "-1.00 dB"
        picture = Picture()
        picture.type, picture.mime, picture.data = 3, "image/png", _COVER
        audio.add_picture(picture)
    elif isinstance(audio, MP4):
        audio["©lyr"] = ["Got me a movie"]
        audio["----:com.apple.iTunes:MOOD"] = [MP4FreeForm(b"Loud")]
        audio["----:com.apple.iTunes:replaygain_album_gain"] = [MP4FreeForm(b"-1.00 dB")]
        audio["covr"] = [MP4Cover(_COVER, imageformat=MP4Cover.FORMAT_PNG)]
    else:  # WAV/AIFF: an ID3 chunk
        audio.tags.add(TIT2(encoding=3, text=["Debaser"]))
        audio.tags.add(TPE1(encoding=3, text=["Pixies"]))
        audio.tags.add(USLT(encoding=3, lang="eng", desc="", text="Got me a movie"))
        audio.tags.add(TXXX(encoding=3, desc="MOOD", text=["Loud"]))
        audio.tags.add(TXXX(encoding=3, desc="REPLAYGAIN_ALBUM_GAIN", text=["-1.00 dB"]))
        audio.tags.add(APIC(encoding=3, mime="image/png", type=3, desc="", data=_COVER))
    audio.save()
    write_track_gain(path, TrackGain(gain_db=4.0, peak=0.125), keep_album=True, id3_chunk=True)


def _track_gain_key(key: str) -> bool:
    upper = key.upper()
    return "REPLAYGAIN_TRACK" in upper or "R128_TRACK" in upper


def _tag_block(path: Path) -> object:
    """Every tag and picture the file holds, track gain aside, in a comparable form."""
    audio = mutagen.File(path)
    if isinstance(audio, FLAC):
        comments = sorted((k.upper(), v) for k, v in audio.tags if not _track_gain_key(k))
        return comments, [(p.type, p.mime, p.data) for p in audio.pictures]
    if isinstance(audio, MP4):
        return {k: v for k, v in audio.tags.items() if not _track_gain_key(k)}
    assert isinstance(audio.tags, ID3)
    return sorted(
        (key, repr(frame)) for key, frame in audio.tags.items() if not _track_gain_key(key)
    )


def _track_gain(path: Path) -> str:
    audio = mutagen.File(path)
    if isinstance(audio, FLAC):
        return audio["REPLAYGAIN_TRACK_GAIN"][0]
    if isinstance(audio, MP4):
        return bytes(audio["----:com.apple.iTunes:replaygain_track_gain"][0]).decode()
    return str(audio.tags["TXXX:REPLAYGAIN_TRACK_GAIN"].text[0])


@pytest.fixture
def lossless(music):
    """A tagged lossless track in the Library, scanned; returns (id, path)."""

    async def _make(ext: str):
        path = music / f"Pixies/Doolittle/Debaser.{ext}"
        _make_tone(ext, path)
        _tag(path, ext)
        await scan_library()
        return await register_file(path), path

    return _make


def _trim(start=0.5, end=2.5, fade_in=0.0, fade_out=1.5) -> dict:
    return {"start": start, "end": end, "fade_in": fade_in, "fade_out": fade_out}


@pytest.mark.parametrize("ext", list(_FORMATS))
async def test_a_trim_keeps_format_quality_tags_and_path_and_undo_restores_it(
    client, lossless, ext
):
    track_id, path = await lossless(ext)
    before, old_bytes = _probe(path), path.read_bytes()
    tags_before, gain_before = _tag_block(path), _track_gain(path)

    response = await client.post(f"/api/audio-editor/tracks/{track_id}/trim", json=_trim())

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["length"] == pytest.approx(2.0, abs=0.01)
    assert path.exists()  # the same path
    after = _probe(path)
    assert after["length"] == pytest.approx(2.0, abs=0.01)
    assert {k: v for k, v in after.items() if k != "length"} == {
        k: v for k, v in before.items() if k != "length"
    }
    assert _tag_block(path) == tags_before
    assert _track_gain(path) != gain_before  # the fade out made it quieter
    entry = (await list_history())[0]
    assert entry.id == body["entry_id"]
    assert entry.label == "Trim: 0:00.5 off the start, 0:01.5 off the end, 1.5 s fade out"

    preview = await client.post(
        f"/api/audio-editor/edits/{body['entry_id']}/undo", json={"dry_run": True}
    )
    assert preview.status_code == 200
    assert preview.json()["blocked"] == []
    undone = await client.post(f"/api/audio-editor/edits/{body['entry_id']}/undo", json={})

    assert undone.status_code == 200, undone.text
    assert path.read_bytes() == old_bytes


async def test_a_track_gets_trimmed_again_as_a_new_edit(client, lossless):
    track_id, path = await lossless("flac")
    first = await client.post(f"/api/audio-editor/tracks/{track_id}/trim", json=_trim(0, 3, 0, 0))

    second = await client.post(
        f"/api/audio-editor/tracks/{track_id}/trim", json=_trim(1, 3, 0.5, 0)
    )

    assert second.status_code == 200, second.text
    assert second.json()["entry_id"] != first.json()["entry_id"]
    assert second.json()["length"] == pytest.approx(2.0, abs=0.01)
    assert (await list_history())[0].label == "Trim: 0:01.0 off the start, 0.5 s fade in"


@pytest.mark.parametrize(
    "cut",
    [
        _trim(1.0, 1.9, 0, 0),  # shorter than 1 s
        _trim(0.0, 2.0, 1.5, 1.0),  # fades that don't fit
        _trim(0.0, _LENGTH, 0, 0),  # nothing changes
        _trim(-0.5, 2.0, 0, 0),  # out of range
        _trim(0.0, _LENGTH + 1, 0, 0),
        _trim(0.0, 2.0, -1, 0),
    ],
)
async def test_a_cut_that_breaks_the_rules_is_refused(client, lossless, cut):
    track_id, path = await lossless("flac")
    old_bytes = path.read_bytes()

    response = await client.post(f"/api/audio-editor/tracks/{track_id}/trim", json=cut)

    assert response.status_code == 422
    assert path.read_bytes() == old_bytes


async def test_a_cut_of_exactly_one_second_is_allowed_despite_float_rounding(client, lossless):
    track_id, _ = await lossless("flac")

    response = await client.post(
        f"/api/audio-editor/tracks/{track_id}/trim", json=_trim(1.1, 2.0999999, 0, 0)
    )

    assert response.status_code == 200, response.text


async def test_a_track_with_a_pending_move_is_refused_and_left_alone(
    client, lossless, navidrome, music
):
    track_id, path = await lossless("flac")
    navidrome.scanning = True
    await apply(
        Edit(
            "Edit track", (FileChange(track_id, TrackTags(title="Debaser (Live)"), relayout=True),)
        )  # fmt: skip
    )
    old_bytes = path.read_bytes()

    response = await client.post(f"/api/audio-editor/tracks/{track_id}/trim", json=_trim())

    assert response.status_code == 409
    assert "Waiting for Navidrome" in response.json()["detail"]
    assert path.read_bytes() == old_bytes
    assert not list((music.parent / "state" / "audio-editor" / "render").glob("**/*.*"))


async def test_trimming_an_unknown_track_is_404(client):
    response = await client.post("/api/audio-editor/tracks/999/trim", json=_trim())

    assert response.status_code == 404
