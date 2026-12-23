"""Saving a Trim (GLOSSARY.md, Trim): checking the cut, rendering it with ffmpeg into a scratch
file of the module's own, copying the track's whole tag block onto it, measuring its track gain
again, and swapping it in through the Library's edit engine (`replace_track_audio`).

Per-format encode settings live in one place, `_encode_args`: lossless formats keep their codec,
sample format and bit depth; lossy ones (MP3, AAC, Vorbis, Opus) are re-encoded once with the
same codec, sample rate and channels, at the source's bitrate in the source's bitrate mode.

Navidrome PID rule: a Trim changes no PID-contributing tag (the tag block is copied unchanged)
and doesn't move the file, and ReplayGain is exempt (docs/navidrome-pid.md), so there's no
`check_pid_impact` result to show.
"""

import asyncio
import json
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import mutagen
from mutagen.flac import FLAC
from mutagen.id3 import ID3
from mutagen.mp3 import MP3, BitrateMode
from mutagen.mp4 import MP4
from mutagen.ogg import OggPage

from bears.core.library_edits import replace_track_audio
from bears.core.replaygain import LoudnessMeasurementError, measure_track_gain, write_track_gain

MIN_LENGTH = 1.0  # seconds: the shortest result a Trim may leave
# Float slack: the page's values are rounded to the millisecond, so `end - start` at the limit
# can come out as 0.9999999.
_SLACK = 1e-6
# Below this a value is no change at all (half a millisecond, the page's rounding).
_NO_CHANGE = 0.0005
RENDER_TIMEOUT_SECONDS = 600


@dataclass(frozen=True)
class Cut:
    start: float
    end: float
    fade_in: float = 0.0
    fade_out: float = 0.0


class CutRefused(Exception):
    """The cut breaks a rule (spec, "The cut rules"); the message is for the user."""


class RenderError(Exception):
    """The Trim couldn't be rendered; the message is for the user. Nothing was changed."""


def check_cut(cut: Cut, length: float) -> None:
    """Raises CutRefused unless `cut` keeps the rules for a track `length` seconds long and
    changes something."""
    if cut.start < 0 or cut.end > length + _SLACK or cut.fade_in < 0 or cut.fade_out < 0:
        raise CutRefused("The cut goes outside the track.")
    kept = cut.end - cut.start
    if kept < MIN_LENGTH - _SLACK:
        raise CutRefused("A Trim must leave at least 1 second.")
    if cut.fade_in + cut.fade_out > kept + _SLACK:
        raise CutRefused("The fades are longer than what the Trim keeps.")
    if (
        cut.start < _NO_CHANGE
        and cut.end > length - _NO_CHANGE
        and cut.fade_in < _NO_CHANGE
        and cut.fade_out < _NO_CHANGE
    ):
        raise CutRefused("Nothing to save: the cut keeps the whole track.")


def label(cut: Cut, length: float) -> str:
    """The edit's label for Recent edits: "Trim: 0:04.2 off the start, 3 s fade out"."""
    parts = []
    if cut.start >= _NO_CHANGE:
        parts.append(f"{_clock(cut.start)} off the start")
    if length - cut.end >= _NO_CHANGE:
        parts.append(f"{_clock(length - cut.end)} off the end")
    if cut.fade_in >= _NO_CHANGE:
        parts.append(f"{round(cut.fade_in, 1):g} s fade in")
    if cut.fade_out >= _NO_CHANGE:
        parts.append(f"{round(cut.fade_out, 1):g} s fade out")
    return "Trim: " + ", ".join(parts) if parts else "Trim"


def _clock(seconds: float) -> str:
    tenths = round(seconds, 1)
    minutes = int(tenths // 60)
    return f"{minutes}:{tenths - minutes * 60:04.1f}"


async def save(track_id: int, path: Path, cut: Cut, label: str, state_dir: Path) -> int:
    """Render `cut` of the track at `path` and swap it in as an undoable edit; returns the edit's
    entry id. Raises RenderError, or EditRefused/EditFailed from the edit engine; either way the
    track is left as it was and the scratch file is gone."""
    folder = state_dir / "audio-editor" / "render"
    folder.mkdir(parents=True, exist_ok=True)
    scratch_dir = Path(tempfile.mkdtemp(dir=folder))
    try:
        # Same suffix, case and all: the engine keeps the path only when the suffix matches.
        scratch = scratch_dir / f"trim{path.suffix}"
        await asyncio.to_thread(_render_tagged, path, cut, scratch)
        result = await replace_track_audio(track_id, scratch, label)
        return result.entry_id
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)


def _render_tagged(path: Path, cut: Cut, scratch: Path) -> None:
    render(path, cut, scratch)
    try:
        copy_tag_block(path, scratch)
    except Exception as exc:
        raise RenderError("Couldn't copy the track's tags onto the trimmed audio.") from exc
    try:
        gain = measure_track_gain(scratch)
    except LoudnessMeasurementError as exc:
        raise RenderError("Couldn't measure the trimmed audio's loudness.") from exc
    try:
        write_track_gain(scratch, gain, keep_album=True, id3_chunk=True)
    except Exception as exc:
        raise RenderError("Couldn't write the trimmed audio's track gain.") from exc


@dataclass(frozen=True)
class _Stream:
    codec: str
    sample_rate: str
    channels: int
    sample_fmt: str
    bits: int | None  # bit depth, when the format has one
    bitrate: int | None = None  # lossy: bits/s (CBR: exact; VBR: the average)
    variable: bool = False  # lossy: whether the bitrate is variable
    quality: float | None = None  # VBR MP3: the LAME -q:a that gives the source's bitrate


def _probe(path: Path) -> _Stream:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_streams",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        stream = json.loads(result.stdout)["streams"][0]
    except FileNotFoundError as exc:
        raise RenderError("ffprobe isn't installed") from exc
    except (subprocess.TimeoutExpired, ValueError, KeyError, IndexError) as exc:
        raise RenderError("Couldn't read the track's audio format.") from exc
    bits = stream.get("bits_per_raw_sample") or stream.get("bits_per_sample")
    codec = stream["codec_name"]
    bitrate, variable, quality = None, False, None
    if codec in _LOSSY_ENCODERS:
        bitrate, variable, quality = _bitrate(path, codec)
    return _Stream(
        codec=codec,
        bitrate=bitrate,
        variable=variable,
        quality=quality,
        sample_rate=str(stream["sample_rate"]),
        channels=int(stream["channels"]),
        sample_fmt=stream["sample_fmt"],
        bits=int(bits) if bits and int(bits) > 0 else None,
    )


def _encode_args(stream: _Stream) -> list[str]:
    """The ffmpeg output options that give the same format and quality as the source. The one
    place per-format encode settings live."""
    common = ["-ar", stream.sample_rate, "-ac", str(stream.channels)]
    if stream.codec in ("flac", "alac") or stream.codec.startswith("pcm_"):
        # Lossless: same codec, sample format and bit depth (a 24-bit FLAC decodes as s32).
        args = ["-c:a", stream.codec, "-sample_fmt", stream.sample_fmt, *common]
        if stream.bits:
            args += ["-bits_per_raw_sample", str(stream.bits)]
        return args
    if stream.codec not in _LOSSY_ENCODERS:
        raise RenderError("Trimming this format isn't supported yet.")
    if stream.bitrate is None:
        raise RenderError("Couldn't read the track's bitrate.")
    rate = str(stream.bitrate)
    args = ["-c:a", _LOSSY_ENCODERS[stream.codec], *common]
    if stream.codec == "mp3":
        # libmp3lame: -b:a is CBR. VBR is its quality mode, at the quality found to give the
        # source's bitrate (its ABR mode, `-abr 1`, undershoots by up to ~20%).
        if stream.variable and stream.quality is not None:
            return args + ["-q:a", f"{stream.quality:.3f}"]
        return args + ["-b:a", rate]
    if stream.codec == "vorbis":
        # libvorbis: min = max = -b:a is CBR. -b:a alone drops bitrate management and becomes a
        # quality guess that undershoots (~15% on noise); a ceiling keeps the average managed.
        ceiling = str(stream.bitrate * 2) if stream.variable else rate
        floor = [] if stream.variable else ["-minrate", rate]
        return args + ["-b:a", rate, *floor, "-maxrate", ceiling]
    if stream.codec == "opus":
        # libopus: `-vbr on` spends what the content needs (~25% under -b:a on noise);
        # `constrained` stays variable but holds the average.
        return args + ["-b:a", rate, "-vbr", "constrained" if stream.variable else "off"]
    # aac: the native encoder's one bitrate mode, an average aimed at -b:a (its -q:a VBR is
    # experimental and takes no bitrate).
    return args + ["-b:a", rate]


# Lossy codecs (ffprobe's name) and the encoder each is rendered with.
_LOSSY_ENCODERS = {"mp3": "libmp3lame", "aac": "aac", "vorbis": "libvorbis", "opus": "libopus"}


@dataclass(frozen=True)
class _Packet:
    size: int  # bytes
    start: float  # seconds
    seconds: float


def _bitrate(path: Path, codec: str) -> tuple[int | None, bool, float | None]:
    """The source's bitrate (bits/s), whether it's variable, and for a VBR MP3 the LAME quality
    that matches it. CBR: the exact rate; VBR: the average. How each codec's mode is read:
    - MP3: the Xing/VBRI/LAME header, through mutagen (`bitrate_mode`; no header means CBR).
    - Vorbis: the identification header's bounds; upper == nominal == lower means CBR.
    - Opus: the packets; one size throughout (the last aside) means CBR (`-vbr off`).
    - AAC: no mode is read; the native encoder only aims at an average, as above.
    """
    if codec == "mp3":
        info = MP3(path).info
        if info.bitrate_mode not in (BitrateMode.VBR, BitrateMode.ABR):
            return (info.bitrate or None), False, None
        average, packets = _packets(path)
        return average, True, _mp3_quality(path, packets)
    if codec == "vorbis":
        with path.open("rb") as file:
            header = OggPage(file).packets[0]
        upper, nominal, lower = struct.unpack("<3i", header[16:28])
        if nominal > 0 and upper == nominal == lower:
            return nominal, False, None
        return _packets(path)[0], True, None
    average, packets = _packets(path)
    if codec == "opus" and len({p.size for p in packets[:-1]}) == 1:
        return round(packets[0].size * 8 / packets[0].seconds), False, None
    return average, True, None


def _packets(path: Path) -> tuple[int | None, list[_Packet]]:
    """The audio stream's average bitrate (its packets' bytes over its duration, so cover art
    and tags don't count) and its packets."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "packet=size,pts_time,duration_time:format=duration",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=120,
        )  # fmt: skip
        data = json.loads(result.stdout)
        packets = [
            _Packet(int(p["size"]), float(p["pts_time"]), float(p["duration_time"]))
            for p in data["packets"]
            if float(p.get("duration_time", 0)) > 0 and "pts_time" in p
        ]
        duration = float(data["format"]["duration"])
    except (subprocess.TimeoutExpired, ValueError, KeyError) as exc:
        raise RenderError("Couldn't read the track's bitrate.") from exc
    if not packets or duration <= 0:
        return None, packets
    return round(sum(p.size for p in packets) * 8 / duration), packets


# Calibrating a VBR MP3's quality: on an excerpt this long from the middle, until within this
# fraction of the source's bitrate there, at most this many encodes.
_CALIBRATION_SECONDS = 30.0
_CALIBRATION_TOLERANCE = 0.02
_CALIBRATION_STEPS = 7


def _mp3_quality(path: Path, packets: list[_Packet]) -> float | None:
    """The LAME VBR quality (-q:a, 0 best .. 9.999) that encodes the source at its own bitrate.
    The MP3 doesn't say which it was made with (ffmpeg's LAME header leaves it 0), so it's
    bisected on an excerpt: quality decides bitrate per content, so the quality that gives the
    excerpt's bitrate gives the whole track's too. None if the excerpt can't be encoded."""
    if not packets:
        return None
    end = packets[-1].start + packets[-1].seconds
    length = min(_CALIBRATION_SECONDS, end - packets[0].start)
    start = packets[0].start + (end - packets[0].start - length) / 2
    window = [p for p in packets if start <= p.start < start + length]
    if not window:
        return None
    target = sum(p.size for p in window) * 8 / sum(p.seconds for p in window)
    best, best_error = None, None
    low, high = 0.0, 9.999  # bitrate falls as -q:a rises
    for _ in range(_CALIBRATION_STEPS):
        quality = (low + high) / 2
        bitrate = _excerpt_bitrate(path, start, length, quality)
        if bitrate is None:
            return best
        error = abs(bitrate - target) / target
        if best_error is None or error < best_error:
            best, best_error = quality, error
        if error <= _CALIBRATION_TOLERANCE:
            break
        if bitrate > target:
            low = quality
        else:
            high = quality
    return best


def _excerpt_bitrate(path: Path, start: float, length: float, quality: float) -> float | None:
    try:
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
             "-ss", f"{start:.6f}", "-t", f"{length:.6f}", "-i", str(path), "-map", "0:a:0",
             "-c:a", "libmp3lame", "-q:a", f"{quality:.3f}", "-write_xing", "0",
             "-f", "mp3", "-"],
            capture_output=True, timeout=RENDER_TIMEOUT_SECONDS,
        )  # fmt: skip
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0 or not result.stdout:
        return None
    return len(result.stdout) * 8 / length


def _filters(cut: Cut) -> str:
    kept = cut.end - cut.start
    chain = [f"atrim=start={cut.start:.6f}:end={cut.end:.6f}", "asetpts=PTS-STARTPTS"]
    if cut.fade_in > 0:
        chain.append(f"afade=t=in:st=0:d={cut.fade_in:.6f}:curve=qsin")
    if cut.fade_out > 0:
        chain.append(f"afade=t=out:st={kept - cut.fade_out:.6f}:d={cut.fade_out:.6f}:curve=qsin")
    return ",".join(chain)


def render(path: Path, cut: Cut, dest: Path) -> None:
    """Render `cut` of `path` into `dest` (same container, from its suffix): a sample-accurate
    cut on the decoded audio, quarter-sine fades, no metadata of ffmpeg's own. Raises
    RenderError and leaves no `dest` behind."""
    args = _encode_args(_probe(path))
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(path), "-map", "0:a:0", "-af", _filters(cut), *args,
                "-map_metadata", "-1", "-map_chapters", "-1",
                "-fflags", "+bitexact", "-flags:a", "+bitexact", str(dest),
            ],
            capture_output=True,
            timeout=RENDER_TIMEOUT_SECONDS,
        )  # fmt: skip
    except FileNotFoundError as exc:
        raise RenderError("ffmpeg isn't installed") from exc
    except subprocess.TimeoutExpired as exc:
        dest.unlink(missing_ok=True)
        raise RenderError(f"ffmpeg took over {RENDER_TIMEOUT_SECONDS} s to render it") from exc
    if result.returncode != 0:
        dest.unlink(missing_ok=True)
        detail = result.stderr.decode(errors="replace").strip().splitlines()[-1:]
        raise RenderError(f"ffmpeg couldn't render the Trim: {(detail or ['no output'])[0]}")


def copy_tag_block(src: Path, dst: Path) -> None:
    """Replace `dst`'s tags with every frame, field and picture of `src`'s, in the format's own
    container: ID3 (MP3, and WAV/AIFF's ID3 chunk), Vorbis comments plus FLAC pictures (FLAC,
    Ogg), MP4 atoms (ALAC, AAC)."""
    source, target = mutagen.File(src), mutagen.File(dst)
    if source is None or target is None:
        raise ValueError(f"not audio mutagen can read: {src} / {dst}")
    if target.tags is None:
        target.add_tags()
    tags = target.tags
    if isinstance(tags, ID3):
        tags.clear()
        for frame in (source.tags or {}).values():
            tags.add(frame)
        version = source.tags.version[1] if isinstance(source.tags, ID3) else 4
        target.save(v2_version=3 if version == 3 else 4)
        return
    if isinstance(target, MP4):
        tags.clear()
        tags.update(source.tags or {})
    else:  # Vorbis comments: a list of (key, value) pairs
        del tags[:]
        tags.extend(list(source.tags or []))
        if isinstance(target, FLAC):
            target.clear_pictures()
            for picture in source.pictures:
                target.add_picture(picture)
    target.save()
