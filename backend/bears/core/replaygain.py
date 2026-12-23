"""ReplayGain: measuring a file's loudness and writing its ReplayGain 2.0 track tags
(GLOSSARY.md, ReplayGain).

Measurement is ffmpeg's `ebur128` filter (integrated loudness and true peak); the gain is
relative to the ReplayGain 2.0 reference of -18 LUFS. Only track gain/peak are ever written:
album gain depends on the whole album as it sits in the library, so any album gain a file brings
along is removed rather than trusted (a Trim, which keeps the file's album, keeps it).

Tag names are the conventional ones per container, so Navidrome and players read them: Vorbis
comments `REPLAYGAIN_TRACK_GAIN`/`_PEAK` (FLAC, Ogg Vorbis, Opus), ID3 `TXXX` frames of the same
name (MP3; stale ReplayGain items in an APEv2 tag are removed too), and
`----:com.apple.iTunes:replaygain_track_*` freeform atoms (MP4). Opus also gets
`R128_TRACK_GAIN` (RFC 7845) from the same measurement, since Navidrome prefers the ReplayGain
tag but falls back to R128; the Opus header's output gain is never touched.

Navidrome PID rule: no realistic PID expression names a loudness tag, so writing these is exempt
from `bears.core.pid.check_pid_impact` (docs/navidrome-pid.md, "ReplayGain is exempt").
"""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import mutagen
from mutagen.apev2 import APENoHeaderError, APEv2
from mutagen.id3 import ID3, TXXX
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus

from bears.core.tags import (
    MP4_FREEFORM_PREFIX,
    REPLAYGAIN_TAGS,
    has_tag_interface,
    is_replaygain_id3_frame,
    is_replaygain_mp4_key,
    open_audio,
)

# ReplayGain 2.0's reference loudness, and Opus' (RFC 7845) R128 reference.
REFERENCE_LUFS = -18.0
R128_REFERENCE_LUFS = -23.0

# A whole album-length track measures in a second or two; this only stops a wedged ffmpeg.
MEASURE_TIMEOUT_SECONDS = 120


class LoudnessMeasurementError(Exception):
    """ffmpeg couldn't measure the file (missing, failed, timed out, or unparseable output)."""


@dataclass(frozen=True)
class TrackGain:
    gain_db: float  # ReplayGain 2.0 track gain, relative to -18 LUFS
    peak: float  # linear true peak, 1.0 = full scale


_LOUDNESS = re.compile(r"Integrated loudness:\s*I:\s*(-?[\d.]+|-?inf)\s*LUFS")
_PEAK = re.compile(r"True peak:\s*Peak:\s*(-?[\d.]+|-?inf)\s*dBFS")


def measure_track_gain(path: Path) -> TrackGain:
    """Measure the file's first audio stream. Raises LoudnessMeasurementError."""
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path),
                "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-",
            ],
            capture_output=True,
            text=True,
            timeout=MEASURE_TIMEOUT_SECONDS,
        )  # fmt: skip
    except FileNotFoundError as exc:
        raise LoudnessMeasurementError("ffmpeg isn't installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise LoudnessMeasurementError(
            f"ffmpeg took over {MEASURE_TIMEOUT_SECONDS} s to measure it"
        ) from exc
    if result.returncode != 0:
        detail = result.stderr.strip().splitlines()[-1:] or ["no output"]
        raise LoudnessMeasurementError(f"ffmpeg failed: {detail[0]}")
    # The summary is the last thing the filter prints.
    loudness = _LOUDNESS.findall(result.stderr)
    peak = _PEAK.findall(result.stderr)
    if not loudness or not peak:
        raise LoudnessMeasurementError("ffmpeg printed no loudness summary")
    peak_dbfs = float(peak[-1])
    return TrackGain(
        gain_db=REFERENCE_LUFS - float(loudness[-1]),
        peak=10 ** (peak_dbfs / 20),
    )


_TRACK_GAIN = "REPLAYGAIN_TRACK_GAIN"
_TRACK_PEAK = "REPLAYGAIN_TRACK_PEAK"
_R128_TRACK_GAIN = "R128_TRACK_GAIN"
_TRACK_TAGS = frozenset({_TRACK_GAIN, _TRACK_PEAK, _R128_TRACK_GAIN})


def _mp4_name(key: str) -> str:
    return key.removeprefix(MP4_FREEFORM_PREFIX).upper()


def _values(gain: TrackGain, opus: bool) -> dict[str, str]:
    gain_db = round(gain.gain_db, 2)
    values = {_TRACK_GAIN: f"{gain_db:+.2f} dB", _TRACK_PEAK: f"{gain.peak:.6f}"}
    if opus:
        # RFC 7845: Q7.8 fixed point (dB x 256) relative to -23 LUFS, i.e. 5 dB below the
        # ReplayGain value. Derived from the written ReplayGain value so the two always agree.
        r128_db = gain_db - (REFERENCE_LUFS - R128_REFERENCE_LUFS)
        values[_R128_TRACK_GAIN] = str(round(r128_db * 256))
    return values


def write_track_gain(
    path: Path, gain: TrackGain, *, keep_album: bool = False, id3_chunk: bool = False
) -> None:
    """Write `gain` as the file's ReplayGain track gain/peak (and, for Opus, R128 track gain),
    replacing any already there and removing any album gain/peak, unless `keep_album` (a Trim:
    the track changed, the album's gain stays as the file had it). Nothing else in the file
    changes. With `id3_chunk`, a WAV/AIFF file gets them in its ID3 chunk (what Navidrome reads
    there); without it, such a file is refused, as Accept leaves those untagged. Raises
    UnsupportedTagFormatError (bears.core.tags) for a file mutagen can't read or without tag
    support (WAV/AIFF, unless `id3_chunk`)."""
    if id3_chunk and not has_tag_interface(path):
        audio = mutagen.File(path)
    else:
        audio = open_audio(path, easy=False)
    if audio.tags is None:
        audio.add_tags()
    values = _values(gain, opus=isinstance(audio, OggOpus))
    replaced = _TRACK_TAGS if keep_album else REPLAYGAIN_TAGS
    tags = audio.tags
    if isinstance(tags, ID3):
        for frame in tags.getall("TXXX"):
            if is_replaygain_id3_frame(frame) and frame.desc.upper() in replaced:
                del tags[frame.HashKey]
        for name, value in values.items():
            tags.add(TXXX(encoding=3, desc=name, text=[value]))
    elif isinstance(audio, MP4):
        for key in list(tags.keys()):
            if is_replaygain_mp4_key(key) and _mp4_name(key) in replaced:
                del tags[key]
        for name, value in values.items():
            tags[MP4_FREEFORM_PREFIX + name.lower()] = [MP4FreeForm(value.encode())]
    else:
        # Vorbis comments (FLAC, Ogg Vorbis, Opus): mutagen matches their keys case-insensitively.
        for name in replaced:
            if name in tags:
                del tags[name]
        for name, value in values.items():
            tags[name] = [value]
    audio.save()
    if isinstance(audio, MP3):
        _remove_from_apev2(path)


def read_replaygain(path: Path) -> dict[str, str]:
    """Every ReplayGain/R128 tag the file holds (`REPLAYGAIN_TAGS`, any spelling), by upper-cased
    name, as text. An mp3's APEv2 tag isn't read. Raises UnsupportedTagFormatError like
    `open_audio`."""
    audio = open_audio(path, easy=False)
    tags = audio.tags
    found: dict[str, str] = {}
    if tags is None:
        return found
    if isinstance(tags, ID3):
        for frame in tags.getall("TXXX"):
            if is_replaygain_id3_frame(frame):
                found[frame.desc.upper()] = str(frame.text[0])
    elif isinstance(audio, MP4):
        for key, values in tags.items():
            if is_replaygain_mp4_key(key):
                found[key.removeprefix(MP4_FREEFORM_PREFIX).upper()] = bytes(values[0]).decode()
    else:
        # Vorbis comments: iterating them yields (key, value) pairs.
        for key, value in tags:
            if key.upper() in REPLAYGAIN_TAGS:
                found[key.upper()] = value
    return found


def _remove_from_apev2(path: Path) -> None:
    """Some taggers put ReplayGain in an mp3's APEv2 tag, which mutagen.File doesn't load and
    players may still read: remove those items, and the whole APEv2 tag if nothing else is left."""
    try:
        ape = APEv2(path)
    except APENoHeaderError:
        return
    owned = [key for key in ape if key.upper() in REPLAYGAIN_TAGS]
    if not owned:
        return
    for key in owned:
        del ape[key]
    if len(ape) == 0:
        ape.delete(path)
    else:
        ape.save(path)
