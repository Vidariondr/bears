"""Add and list embedded pictures straight through mutagen, independent of bears.core.covers, so
the cover tests can set up and check pictures the code under test didn't write."""

import base64
from pathlib import Path

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, PictureType
from mutagen.mp3 import MP3

BACK = PictureType.COVER_BACK
FRONT = PictureType.COVER_FRONT
OTHER = PictureType.OTHER


def add_picture(path: Path, data: bytes, kind: int = BACK, desc: str = "back") -> None:
    audio = mutagen.File(path)
    if isinstance(audio, MP3):
        if audio.tags is None:
            audio.add_tags()
        audio.tags.add(APIC(encoding=3, mime="image/png", type=kind, desc=desc, data=data))
    elif isinstance(audio, FLAC):
        audio.add_picture(_picture(data, kind))
    else:  # Ogg Vorbis / Opus
        encoded = base64.b64encode(_picture(data, kind).write()).decode("ascii")
        audio["metadata_block_picture"] = [*audio.get("metadata_block_picture", []), encoded]
    audio.save()


def add_back_cover(path: Path, data: bytes) -> None:
    add_picture(path, data, BACK)


def back_covers(path: Path) -> list[bytes]:
    return [data for kind, data in pictures(path) if kind == BACK]


def pictures(path: Path) -> list[tuple[int, bytes]]:
    """Every embedded picture as (picture type, image bytes)."""
    audio = mutagen.File(path)
    if isinstance(audio, MP3):
        frames = audio.tags.getall("APIC") if audio.tags is not None else []
        return [(f.type, f.data) for f in frames]
    if isinstance(audio, FLAC):
        return [(p.type, p.data) for p in audio.pictures]
    found = [Picture(base64.b64decode(v)) for v in (audio.get("metadata_block_picture") or [])]
    return [(p.type, p.data) for p in found]


def _picture(data: bytes, kind: int) -> Picture:
    picture = Picture()
    picture.type = kind
    picture.mime = "image/png"
    picture.data = data
    return picture
