"""Seam: `bears.core.replaygain`, measuring a file's loudness and writing its ReplayGain 2.0
track tags (GLOSSARY.md, ReplayGain). Driven with generated tones."""

import pytest
from mutagen.apev2 import APENoHeaderError, APEv2

from bears.core.replaygain import (
    LoudnessMeasurementError,
    TrackGain,
    measure_track_gain,
    read_replaygain,
    write_track_gain,
)
from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags, write_tags
from bears.tests.core.replaygain_helpers import opus_head, plant, replaygain_tags


def test_a_loud_track_gets_a_more_negative_gain_than_a_quiet_one(tone_file, tmp_path):
    loud = measure_track_gain(tone_file("flac", volume=6.0, dest=tmp_path / "loud.flac"))
    quiet = measure_track_gain(tone_file("flac", volume=0.5, dest=tmp_path / "quiet.flac"))

    assert loud.gain_db < quiet.gain_db
    assert loud.peak > quiet.peak


def test_gain_is_relative_to_minus_18_lufs(tone_file):
    # The sine source plays at amplitude 1/8: about -22 LUFS for a 440 Hz mono tone, so its
    # ReplayGain 2.0 gain is about +4 dB and its peak about 0.125.
    measured = measure_track_gain(tone_file("flac"))

    assert measured.gain_db == pytest.approx(4.2, abs=0.5)
    assert measured.peak == pytest.approx(0.125, abs=0.01)


def test_a_file_ffmpeg_cannot_decode_is_reported(tmp_path):
    path = tmp_path / "track.mp3"
    path.write_bytes(b"not audio at all")

    with pytest.raises(LoudnessMeasurementError, match="ffmpeg failed"):
        measure_track_gain(path)


@pytest.mark.parametrize("ext", ["mp3", "flac", "m4a", "ogg"])
def test_track_gain_and_peak_are_written_in_replaygain_format(tone_file, ext):
    path = tone_file(ext)

    write_track_gain(path, TrackGain(gain_db=-6.5234, peak=0.98855312))

    assert replaygain_tags(path) == {
        "REPLAYGAIN_TRACK_GAIN": "-6.52 dB",
        "REPLAYGAIN_TRACK_PEAK": "0.988553",
    }


def test_opus_gets_r128_track_gain_too_and_keeps_its_header_gain(tone_file):
    path = tone_file("opus")
    head = opus_head(path)

    write_track_gain(path, TrackGain(gain_db=-6.5234, peak=0.98855312))

    # R128 is Q7.8 fixed point relative to -23 LUFS: round((-6.52 - 5) * 256) = -2949.
    assert replaygain_tags(path) == {
        "REPLAYGAIN_TRACK_GAIN": "-6.52 dB",
        "REPLAYGAIN_TRACK_PEAK": "0.988553",
        "R128_TRACK_GAIN": "-2949",
    }
    assert opus_head(path) == head


@pytest.mark.parametrize("ext", ["mp3", "flac", "m4a", "opus"])
def test_stale_track_gain_is_replaced_and_album_gain_removed(tone_file, ext):
    path = tone_file(ext)
    stale = {
        "replaygain_track_gain": "+9.99 dB",
        "replaygain_track_peak": "0.100000",
        "replaygain_album_gain": "-1.00 dB",
        "replaygain_album_peak": "0.500000",
    }
    if ext == "opus":
        stale |= {"r128_track_gain": "1234", "r128_album_gain": "-256"}
    plant(path, stale)

    write_track_gain(path, TrackGain(gain_db=2.0, peak=0.5))

    expected = {"REPLAYGAIN_TRACK_GAIN": "+2.00 dB", "REPLAYGAIN_TRACK_PEAK": "0.500000"}
    if ext == "opus":
        expected["R128_TRACK_GAIN"] = "-768"
    assert replaygain_tags(path) == expected


def test_other_tags_are_left_alone(tone_file):
    path = tone_file("mp3")
    write_tags(path, TrackTags(title="Wave of Mutilation", artist="Pixies"))

    write_track_gain(path, TrackGain(gain_db=2.0, peak=0.5))

    assert read_tags(path) == TrackTags(title="Wave of Mutilation", artist="Pixies")


def test_stale_replaygain_in_an_mp3s_apev2_tag_is_removed(tone_file):
    path = tone_file("mp3")
    write_tags(path, TrackTags(title="Wave of Mutilation"))
    ape = APEv2()
    ape["Replaygain_Track_Gain"] = "+9.99 dB"
    ape["REPLAYGAIN_ALBUM_GAIN"] = "-1.00 dB"
    ape["replaygain_album_peak"] = "0.500000"
    ape.save(path)

    write_track_gain(path, TrackGain(gain_db=2.0, peak=0.5))

    # Nothing else was in the APEv2 tag, so the whole tag is gone.
    with pytest.raises(APENoHeaderError):
        APEv2(path)
    assert replaygain_tags(path) == {
        "REPLAYGAIN_TRACK_GAIN": "+2.00 dB",
        "REPLAYGAIN_TRACK_PEAK": "0.500000",
    }
    assert read_tags(path).title == "Wave of Mutilation"


def test_other_items_in_an_mp3s_apev2_tag_are_kept(tone_file):
    path = tone_file("mp3")
    ape = APEv2()
    ape["REPLAYGAIN_TRACK_PEAK"] = "0.100000"
    ape["Artist"] = "Pixies"
    ape.save(path)

    write_track_gain(path, TrackGain(gain_db=2.0, peak=0.5))

    assert {key: str(value) for key, value in APEv2(path).items()} == {"Artist": "Pixies"}


def test_a_file_without_tag_support_is_refused(tone_file):
    with pytest.raises(UnsupportedTagFormatError):
        write_track_gain(tone_file("wav"), TrackGain(gain_db=2.0, peak=0.5))


@pytest.mark.parametrize("ext", ["mp3", "flac", "m4a", "ogg", "opus"])
def test_album_gain_can_be_kept(tone_file, ext):
    # A Trim re-measures the track but leaves the album's gain as the file had it.
    path = tone_file(ext)
    plant(path, {"replaygain_track_gain": "+9.00 dB", "replaygain_album_gain": "-1.00 dB"})

    write_track_gain(path, TrackGain(gain_db=2.0, peak=0.5), keep_album=True)

    tags = replaygain_tags(path)
    assert tags["REPLAYGAIN_TRACK_GAIN"] == "+2.00 dB"
    assert tags["REPLAYGAIN_ALBUM_GAIN"] == "-1.00 dB"


@pytest.mark.parametrize("ext", ["wav", "aiff"])
def test_a_wav_or_aiff_files_id3_chunk_can_take_track_gain(tone_file, ext):
    path = tone_file(ext)
    plant(path, {"replaygain_album_gain": "-1.00 dB"})

    write_track_gain(path, TrackGain(gain_db=2.0, peak=0.5), keep_album=True, id3_chunk=True)

    assert replaygain_tags(path) == {
        "REPLAYGAIN_TRACK_GAIN": "+2.00 dB",
        "REPLAYGAIN_TRACK_PEAK": "0.500000",
        "REPLAYGAIN_ALBUM_GAIN": "-1.00 dB",
    }


@pytest.mark.parametrize("ext", ["mp3", "flac", "m4a", "ogg", "opus"])
def test_read_replaygain_reads_back_what_was_written(tone_file, ext):
    path = tone_file(ext)
    write_track_gain(path, TrackGain(gain_db=-6.5234, peak=0.98855312))

    assert read_replaygain(path) == replaygain_tags(path)
    assert read_replaygain(path)["REPLAYGAIN_TRACK_GAIN"] == "-6.52 dB"


@pytest.mark.parametrize("ext", ["mp3", "flac", "m4a", "opus"])
def test_read_replaygain_reads_another_taggers_spelling(tone_file, ext):
    path = tone_file(ext)
    plant(path, {"replaygain_album_gain": "-1.00 dB"})

    assert read_replaygain(path) == {"REPLAYGAIN_ALBUM_GAIN": "-1.00 dB"}


@pytest.mark.parametrize("ext", ["mp3", "flac", "m4a"])
def test_read_replaygain_ignores_other_tags(tone_file, ext):
    path = tone_file(ext)
    assert read_replaygain(path) == {}

    write_tags(path, TrackTags(title="Wave of Mutilation", artist="Pixies"))

    assert read_replaygain(path) == {}


def test_read_replaygain_refuses_a_file_without_tag_support(tone_file):
    with pytest.raises(UnsupportedTagFormatError):
        read_replaygain(tone_file("wav"))
