"""What the Audio editor reads from a track's file: its audio properties (for the header) and the
waveform's peaks, decoded with ffmpeg."""

import hashlib
import json
import re
import threading
from array import array
from dataclasses import dataclass
from pathlib import Path

import mutagen

from bears.modules.audio_editor import ffmpeg

PEAKS_PER_SECOND = 100
# Decoded at this rate so that one min/max pair covers a whole number of samples.
_PEAK_RATE = 10_000
_SAMPLES_PER_PEAK = _PEAK_RATE // PEAKS_PER_SECOND
_PEAK_TIMEOUT_SECONDS = 300


class PeaksError(Exception):
    """The file couldn't be decoded into peaks; the message is for the user."""


_UNREADABLE = "Couldn't read the track's audio."


@dataclass(frozen=True)
class AudioInfo:
    length: float | None  # seconds
    bitrate: int | None  # bits per second
    sample_rate: int | None
    channels: int | None


def audio_info(path: Path) -> AudioInfo:
    """The file's length (as it decodes: `decoded_length`), bitrate, sample rate and channels;
    all None when it can't be read. Opus has no header bitrate, so it's the file's average."""
    try:
        info = mutagen.File(path).info
    except Exception:  # mutagen raises its own error per format, or None.info
        return AudioInfo(None, None, None, None)
    length = decoded_length(path) or getattr(info, "length", None) or None
    bitrate = getattr(info, "bitrate", None) or None
    if bitrate is None and length:
        bitrate = round(path.stat().st_size * 8 / length)
    return AudioInfo(
        length, bitrate, getattr(info, "sample_rate", None), getattr(info, "channels", None)
    )


class _LengthUnknown(Exception):
    pass


def decoded_length(path: Path) -> float | None:
    """How long the audio plays, in seconds; None when it can't be read. ffprobe's length, which
    leaves out MP3 and AAC encoder delay and padding (mutagen counts them: a 2 s MP3 reads
    2.04 s). For Opus ffprobe counts the pre-skip too (`initial_padding`, at 48 kHz), so that's
    taken off."""
    try:
        result = ffmpeg.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "a:0",
                "-show_entries", "stream=codec_name,duration,initial_padding:format=duration",
                "-of", "json", str(path),
            ],
            timeout=60,
            error=_LengthUnknown,
            failed="",
        )  # fmt: skip
        data = json.loads(result.stdout)
        stream = data["streams"][0]
        length = float(stream.get("duration") or data["format"]["duration"])
    except (_LengthUnknown, ValueError, KeyError, IndexError):
        return None
    if stream.get("codec_name") == "opus":
        length -= int(stream.get("initial_padding") or 0) / 48000
    return length if length > 0 else None


def peaks(path: Path) -> bytes:
    """The whole track's waveform: one (min, max) pair per 1/100 s, every channel folded into
    one, as signed bytes (-127..127) interleaved min, max, min, max... An hour is about 720 kB.
    Raises PeaksError."""
    out = bytearray()
    chunk = _SAMPLES_PER_PEAK * 2 * 1000  # 1,000 pairs (10 s) of 16-bit samples per read
    with ffmpeg.stream(
        [
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path),
            "-map", "0:a:0", "-ac", "1", "-ar", str(_PEAK_RATE), "-f", "s16le", "-",
        ],
        timeout=_PEAK_TIMEOUT_SECONDS,
        error=PeaksError,
        failed=_UNREADABLE,
    ) as decoded:  # fmt: skip
        while block := decoded.read(chunk):
            if len(block) % 2:
                block += decoded.read(1)
            samples = array("h", block)
            for i in range(0, len(samples), _SAMPLES_PER_PEAK):
                window = samples[i : i + _SAMPLES_PER_PEAK]
                out.append(_byte(min(window)))
                out.append(_byte(max(window)))
    return bytes(out)


def _byte(sample: int) -> int:
    """A 16-bit sample as a signed byte (-127..127), stored unsigned for the bytearray."""
    return round(sample * 127 / 32768) & 0xFF


# Formats browsers can't play, and what the preview sends instead.
_PREVIEW_AS = {".aif": ".flac", ".aiff": ".flac"}
_PREVIEW_TIMEOUT_SECONDS = 600
_preview_lock = threading.Lock()


class PreviewError(Exception):
    """The preview copy of a file browsers can't play couldn't be made; the message is for the
    user."""


def preview_file(path: Path, state_dir: Path) -> Path:
    """The file to stream for the editor's preview: the track itself, or for AIFF a FLAC copy.
    The copy is made once and kept in the module's folder under `state_dir` until another track
    needs one (one track is open in the editor at a time). Raises PreviewError."""
    suffix = _PREVIEW_AS.get(path.suffix.lower())
    if suffix is None:
        return path
    folder = state_dir / "audio-editor" / "preview"
    stat = path.stat()
    key = hashlib.sha1(f"{path}\0{stat.st_size}\0{stat.st_mtime_ns}".encode()).hexdigest()
    target = folder / f"{key}{suffix}"
    with _preview_lock:  # the player's first Range requests arrive together
        if target.exists():
            return target
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.iterdir():
            old.unlink(missing_ok=True)
        partial = folder / f"{key}.partial{suffix}"
        ffmpeg.run(
            [
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(path), "-map", "0:a:0", "-map_metadata", "-1", "-c:a", "flac",
                str(partial),
            ],
            timeout=_PREVIEW_TIMEOUT_SECONDS,
            error=PreviewError,
            failed="Couldn't convert the track for the preview.",
            output=partial,
        )  # fmt: skip
        partial.replace(target)
        return target


# Trim silence: audio below this level is silence; each suggested cut point is padded this far
# into the silence so the music's first and last moments are kept.
SILENCE_DB = -50
SILENCE_PADDING = 0.05
_SILENCE_MIN_SECONDS = 0.05  # shorter dips aren't silence (silencedetect's `d`)
_SILENCE_TIMEOUT_SECONDS = 300
_SILENCE_EDGE = 0.1  # how near a track's end a silence must reach to be the trailing silence
_SILENCE_LINE = re.compile(r"silence_(start|end): (-?[\d.]+)")


class SilenceError(Exception):
    """The file couldn't be decoded to find its silence; the message is for the user."""


def silence(path: Path) -> tuple[float, float]:
    """Trim silence's suggestion, (start, end) in seconds: where the audio first and last rises
    above SILENCE_DB, padded by SILENCE_PADDING and kept within the track. The whole track when
    there's no silence at either end (or nothing but silence). Raises SilenceError."""
    length = audio_info(path).length
    if length is None:
        raise SilenceError("Couldn't read the track's length.")
    result = ffmpeg.run(
        [
            "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path),
            "-map", "0:a:0",
            "-af", f"silencedetect=noise={SILENCE_DB}dB:d={_SILENCE_MIN_SECONDS}",
            "-f", "null", "-",
        ],
        timeout=_SILENCE_TIMEOUT_SECONDS,
        error=SilenceError,
        failed=_UNREADABLE,
    )  # fmt: skip
    stderr = result.stderr.decode(errors="replace")
    # (start, end) of each silence; an end is None when the silence runs off the end unreported.
    spans: list[list[float | None]] = []
    for kind, value in _SILENCE_LINE.findall(stderr):
        if kind == "start":
            spans.append([float(value), None])
        elif spans:
            spans[-1][1] = float(value)
    # A point that doesn't move stays exactly 0 or the track's length (unrounded), so the editor
    # can tell there's nothing to cut; a moved one is rounded to the millisecond.
    start, end = 0.0, length
    if spans and (spans[0][0] or 0.0) <= _SILENCE_EDGE and spans[0][1] is not None:
        start = max(0.0, round(spans[0][1] - SILENCE_PADDING, 3))
    if spans and (spans[-1][1] is None or spans[-1][1] >= length - _SILENCE_EDGE):
        end = min(length, round((spans[-1][0] or 0.0) + SILENCE_PADDING, 3))
    if end <= start:  # nothing but silence: nothing sensible to suggest
        return 0.0, length
    return start, end
