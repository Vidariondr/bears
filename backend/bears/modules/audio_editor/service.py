"""What the Audio editor reads from a track's file: its audio properties (for the header) and the
waveform's peaks, decoded with ffmpeg."""

import subprocess
from array import array
from dataclasses import dataclass
from pathlib import Path

import mutagen

PEAKS_PER_SECOND = 100
# Decoded at this rate so that one min/max pair covers a whole number of samples.
_PEAK_RATE = 10_000
_SAMPLES_PER_PEAK = _PEAK_RATE // PEAKS_PER_SECOND
_PEAK_TIMEOUT_SECONDS = 300


class PeaksError(Exception):
    """ffmpeg couldn't decode the file into peaks."""


@dataclass(frozen=True)
class AudioInfo:
    length: float | None  # seconds
    bitrate: int | None  # bits per second
    sample_rate: int | None
    channels: int | None


def audio_info(path: Path) -> AudioInfo:
    """The file's length, bitrate, sample rate and channels; all None when it can't be read.
    Opus has no header bitrate, so it's the file's average."""
    try:
        info = mutagen.File(path).info
    except Exception:  # mutagen raises its own error per format, or None.info
        return AudioInfo(None, None, None, None)
    length = getattr(info, "length", None) or None
    bitrate = getattr(info, "bitrate", None) or None
    if bitrate is None and length:
        bitrate = round(path.stat().st_size * 8 / length)
    return AudioInfo(
        length, bitrate, getattr(info, "sample_rate", None), getattr(info, "channels", None)
    )


def peaks(path: Path) -> bytes:
    """The whole track's waveform: one (min, max) pair per 1/100 s, every channel folded into
    one, as signed bytes (-127..127) interleaved min, max, min, max... An hour is about 720 kB.
    Raises PeaksError."""
    try:
        process = subprocess.Popen(
            [
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path),
                "-map", "0:a:0", "-ac", "1", "-ar", str(_PEAK_RATE), "-f", "s16le", "-",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )  # fmt: skip
    except FileNotFoundError as exc:
        raise PeaksError("ffmpeg isn't installed") from exc
    out = bytearray()
    chunk = _SAMPLES_PER_PEAK * 2 * 1000  # 1,000 pairs (10 s) of 16-bit samples per read
    assert process.stdout is not None
    while block := process.stdout.read(chunk):
        if len(block) % 2:
            block += process.stdout.read(1)
        samples = array("h", block)
        for i in range(0, len(samples), _SAMPLES_PER_PEAK):
            window = samples[i : i + _SAMPLES_PER_PEAK]
            out.append(_byte(min(window)))
            out.append(_byte(max(window)))
    try:
        _, stderr = process.communicate(timeout=_PEAK_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        raise PeaksError(f"ffmpeg took over {_PEAK_TIMEOUT_SECONDS} s to decode it") from exc
    if process.returncode != 0:
        detail = stderr.decode(errors="replace").strip().splitlines()[-1:] or ["no output"]
        raise PeaksError(f"ffmpeg couldn't decode it: {detail[0]}")
    return bytes(out)


def _byte(sample: int) -> int:
    """A 16-bit sample as a signed byte (-127..127), stored unsigned for the bytearray."""
    return round(sample * 127 / 32768) & 0xFF
