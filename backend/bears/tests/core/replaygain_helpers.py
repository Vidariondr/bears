"""Reading and planting ReplayGain tags (GLOSSARY.md, ReplayGain) under each container's
conventional names, the way Navidrome and players see them, for tests of `bears.core.replaygain`."""

from pathlib import Path

import mutagen
from mutagen.id3 import ID3, TXXX
from mutagen.mp4 import MP4, MP4FreeForm

from bears.core.replaygain import MP4_FREEFORM_PREFIX as _MP4_PREFIX


def replaygain_tags(path: Path) -> dict[str, str]:
    """Every ReplayGain/R128 tag in the file, by upper-cased name."""
    audio = mutagen.File(path)
    found: dict[str, str] = {}
    if isinstance(audio.tags, ID3):
        for frame in audio.tags.getall("TXXX"):
            found[frame.desc.upper()] = str(frame.text[0])
    elif isinstance(audio, MP4):
        for key, values in (audio.tags or {}).items():
            if key.startswith(_MP4_PREFIX):
                found[key[len(_MP4_PREFIX) :].upper()] = bytes(values[0]).decode()
    else:
        for key, value in audio.tags or []:
            found[key.upper()] = value
    return {k: v for k, v in found.items() if k.startswith(("REPLAYGAIN_", "R128_"))}


def plant(path: Path, tags: dict[str, str]) -> None:
    """Write these tags as some other tagger might have (names given in lower case)."""
    audio = mutagen.File(path)
    if audio.tags is None:
        audio.add_tags()
    for name, value in tags.items():
        if isinstance(audio.tags, ID3):
            audio.tags.add(TXXX(encoding=3, desc=name.lower(), text=[value]))
        elif isinstance(audio, MP4):
            audio.tags[_MP4_PREFIX + name.lower()] = [MP4FreeForm(value.encode())]
        else:
            audio.tags[name.lower()] = [value]
    audio.save()


def opus_head(path: Path) -> bytes:
    """The OpusHead packet (RFC 7845), which carries the header's output gain."""
    data = path.read_bytes()
    start = data.index(b"OpusHead")
    return data[start : start + 19]
