"""The quality scale a Soulseek file is placed on (spec "Soulseek search and choice"), best first.
The quality floor and ceiling in Settings are two points on it.

A file's place comes from what slskd's search response says about it: extension, bit rate, bit
depth and the VBR flag. A file whose quality can't be told goes to the lowest rung of its kind
(a FLAC with no bit depth counts as 16-bit, an MP3 with no bit rate as "lower")."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rung:
    id: str
    label: str  # what the Settings page shows


SCALE: tuple[Rung, ...] = (
    Rung("flac-24", "FLAC 24-bit"),
    Rung("flac-16", "FLAC 16-bit"),
    Rung("lossless", "Other lossless (ALAC, WAV)"),
    Rung("mp3-320", "MP3 320"),
    Rung("mp3-v0", "MP3 V0"),
    Rung("lossy-256", "AAC, Opus or Vorbis 256 kbps or more"),
    Rung("mp3-256", "MP3 256"),
    Rung("192", "192 kbps or more (MP3 V2)"),
    Rung("lower", "Lower (MP3 128)"),
)
IDS = tuple(r.id for r in SCALE)
DEFAULT_CEILING = "flac-16"
DEFAULT_FLOOR = "mp3-v0"

_LOSSLESS = {"wav", "alac", "aiff", "aif", "ape", "wv"}
_GOOD_LOSSY = {"m4a", "aac", "ogg", "opus"}
# An MP3 V0's average bit rate is around 245 kbps; V2's around 190.
_V0_AVERAGE = 220


def place(
    extension: str,
    bit_rate: int | None,
    bit_depth: int | None,
    variable_bit_rate: bool | None,
) -> int:
    """The file's position on `SCALE` (0 = best)."""
    rate = bit_rate or 0
    if extension == "flac":
        return IDS.index("flac-24" if (bit_depth or 0) >= 24 else "flac-16")
    if extension in _LOSSLESS or (extension == "m4a" and bit_depth):  # an .m4a with a bit
        return IDS.index("lossless")  # depth is ALAC
    if extension == "mp3":
        if rate >= 320 and not variable_bit_rate:
            return IDS.index("mp3-320")
        if rate >= _V0_AVERAGE and variable_bit_rate is not False and rate != 256:
            return IDS.index("mp3-v0")
    elif extension in _GOOD_LOSSY and rate >= 256:
        return IDS.index("lossy-256")
    if extension == "mp3" and rate >= 256:
        return IDS.index("mp3-256")
    if rate >= 192:
        return IDS.index("192")
    return IDS.index("lower")


def within(position: int, floor: str, ceiling: str) -> bool:
    """Whether a file at `position` is inside the range (both ends included)."""
    return IDS.index(ceiling) <= position <= IDS.index(floor)
