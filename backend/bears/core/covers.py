"""Cover images: the Embedded cover inside an audio file, the Folder cover beside it, and
fetching one from a URL.

The picture counterpart of `bears.core.tags`, for the same containers (MP3, FLAC, MP4/M4A, Ogg
Vorbis, Opus; WAV/AIFF raise UnsupportedTagFormatError). Bears only handles JPEG and PNG, told
apart by their magic bytes; it never decodes or re-encodes an image.

The "front cover" is the picture marked as the front cover, or else one marked "other" (plenty
of taggers store the cover that way). Writing a front cover replaces only that picture, leaving a
back cover or booklet scans alone; `clear_pictures` removes them all. MP4 has no picture types,
so there the front cover is simply the first picture.

Navidrome PID rule: pictures aren't part of any PID expression, and a Folder cover isn't a track,
so writing or clearing them on their own never changes a PID. Cover writes are therefore exempt
from `bears.core.pid.check_pid_impact` (docs/navidrome-pid.md, "Cover art is exempt").
"""

import base64
import json
import logging
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, PictureType
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.ogg import OggFileType
from starlette.responses import Response

from bears.core import http
from bears.core.files import atomic_write_bytes
from bears.core.tags import UnsupportedTagFormatError, open_audio

logger = logging.getLogger(__name__)

_FRONT = PictureType.COVER_FRONT
_OTHER = PictureType.OTHER
_VORBIS_PICTURE_KEY = "metadata_block_picture"
# The pre-METADATA_BLOCK_PICTURE way of embedding art in Vorbis comments; cleared, never written.
_LEGACY_VORBIS_KEYS = ("coverart", "coverartmime")

_MAGIC = {
    b"\xff\xd8\xff": ("image/jpeg", "jpg"),
    b"\x89PNG\r\n\x1a\n": ("image/png", "png"),
}


class UnsupportedImageError(Exception):
    """The bytes aren't a JPEG or PNG image."""


class CoverDownloadError(Exception):
    """A cover URL couldn't be fetched, or didn't hold a JPEG or PNG image. The message is plain
    copy for the user ("couldn't download the cover"); the underlying error goes to the log."""


@dataclass(frozen=True)
class CoverImage:
    data: bytes
    mime: str  # "image/jpeg" | "image/png"

    @classmethod
    def from_bytes(cls, data: bytes) -> "CoverImage":
        for magic, (mime, _ext) in _MAGIC.items():
            if data.startswith(magic):
                return cls(data, mime)
        raise UnsupportedImageError("not a JPEG or PNG image")

    @property
    def ext(self) -> str:
        return "png" if self.mime == "image/png" else "jpg"


def cover_response(cover: "CoverImage | Path | None") -> Response | None:
    """A cover (an Embedded one, or a Folder cover file) as an HTTP answer: only when its bytes
    are a JPEG or PNG, typed by those bytes and sent with `nosniff`, never with the type a tag
    or a file name claims (an SVG or HTML "cover" would run script in Bears' page). None when
    there's no cover or it isn't one Bears serves (a `folder.webp` included): the caller answers
    as it does for a missing cover."""
    if cover is None:
        return None
    try:
        data = cover.read_bytes() if isinstance(cover, Path) else cover.data
        image = CoverImage.from_bytes(data)
    except (OSError, UnsupportedImageError):
        return None
    return Response(
        content=image.data, media_type=image.mime, headers={"X-Content-Type-Options": "nosniff"}
    )


# JPEG Start Of Frame markers (they carry the size): SOF0-SOF15 but DHT (C4), JPG (C8), DAC (CC).
_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
# Markers without a length field: TEM and RST0-7 (SOI/EOI never appear between segments).
_JPEG_STANDALONE = {0x01, *range(0xD0, 0xD8)}


def image_size(image: CoverImage) -> tuple[int, int] | None:
    """The cover's (width, height) in pixels, read from its header without decoding it: a PNG's
    IHDR chunk or a JPEG's Start Of Frame segment. None when it isn't there (truncated or
    malformed data, or not a JPEG or PNG)."""
    data = image.data
    if image.mime == "image/png":
        if len(data) < 24 or data[12:16] != b"IHDR":
            return None
        width, height = struct.unpack(">II", data[16:24])
        return (width, height) if width and height else None
    if image.mime != "image/jpeg":
        return None
    pos = 2  # past SOI
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return None
        marker = data[pos + 1]
        if marker == 0xFF:  # fill byte before a marker
            pos += 1
            continue
        if marker in _JPEG_STANDALONE:
            pos += 2
            continue
        (length,) = struct.unpack(">H", data[pos + 2 : pos + 4])
        if marker in _JPEG_SOF:
            if pos + 9 > len(data):
                return None
            height, width = struct.unpack(">HH", data[pos + 5 : pos + 9])
            return (width, height) if width and height else None
        if marker == 0xDA or length < 2:  # scan data before any frame header, or garbage
            return None
        pos += 2 + length
    return None


def _sniff(data: bytes, declared_mime: str | None) -> CoverImage:
    """An embedded picture as found: its real type when recognisable, else what it claims."""
    try:
        return CoverImage.from_bytes(data)
    except UnsupportedImageError:
        return CoverImage(data, declared_mime or "application/octet-stream")


def _picture_capable(audio: Any) -> Any:
    """Narrow an `open_audio(path, easy=False)` result to the containers whose pictures Bears
    handles, giving it an empty tag block if it has none yet."""
    if not isinstance(audio, (MP3, FLAC, MP4, OggFileType)):
        raise UnsupportedTagFormatError(
            f"{type(audio).__name__} files have no supported picture interface: {audio.filename}"
        )
    if audio.tags is None:
        audio.add_tags()
    return audio


def _pick_front(pictures: list[Any]) -> Any | None:
    """The front cover among typed pictures (ID3 APIC / FLAC Picture), else one typed "other"."""
    for kind in (_FRONT, _OTHER):
        for picture in pictures:
            if picture.type == kind:
                return picture
    return None


def _without_front(pictures: list[Any]) -> list[Any]:
    """`pictures` minus whatever `_pick_front` treats as the front cover: every picture typed
    front cover, or else the "other" picture standing in for it. Back covers, booklets and an
    "other" beside a real front cover stay."""
    front = _pick_front(pictures)
    if front is None:
        return list(pictures)
    if front.type == _FRONT:
        return [p for p in pictures if p.type != _FRONT]
    return [p for p in pictures if p is not front]


def _vorbis_pictures(audio: Any) -> list[Picture]:
    pictures = []
    for value in audio.tags.get(_VORBIS_PICTURE_KEY) or []:
        try:
            pictures.append(Picture(base64.b64decode(value)))
        except Exception:
            logger.warning("skipping an unreadable embedded picture in %s", audio.filename)
    return pictures


def read_front_cover(path: Path) -> CoverImage | None:
    """The file's Embedded cover, or None when it has none."""
    audio = _picture_capable(open_audio(path, easy=False))
    if isinstance(audio, MP4):
        covers = audio.tags.get("covr") or []
        if not covers:
            return None
        cover = covers[0]
        declared = "image/png" if cover.imageformat == MP4Cover.FORMAT_PNG else "image/jpeg"
        return _sniff(bytes(cover), declared)
    if isinstance(audio, MP3):
        front = _pick_front(audio.tags.getall("APIC"))
    elif isinstance(audio, FLAC):
        front = _pick_front(audio.pictures)
    else:
        front = _pick_front(_vorbis_pictures(audio))
    return _sniff(front.data, front.mime) if front is not None else None


def find_front_cover(path: Path) -> CoverImage | None:
    """Like `read_front_cover`, but a format that can't hold pictures (WAV/AIFF) simply has
    none instead of raising."""
    try:
        return read_front_cover(path)
    except UnsupportedTagFormatError:
        return None


def write_front_cover(path: Path, image: CoverImage) -> None:
    """Make `image` the file's front cover, replacing only the picture `read_front_cover` reads
    as the front cover (see `_without_front`)."""
    audio = _picture_capable(open_audio(path, easy=False))
    if isinstance(audio, MP4):
        imageformat = MP4Cover.FORMAT_PNG if image.mime == "image/png" else MP4Cover.FORMAT_JPEG
        rest = list(audio.tags.get("covr") or [])[1:]
        audio.tags["covr"] = [MP4Cover(image.data, imageformat=imageformat), *rest]
    elif isinstance(audio, MP3):
        _write_id3_front(audio.tags, image)
    elif isinstance(audio, FLAC):
        kept = _without_front(audio.pictures)
        audio.metadata_blocks = [
            block
            for block in audio.metadata_blocks
            if not isinstance(block, Picture) or any(block is p for p in kept)
        ]
        audio.add_picture(_flac_picture(image))
    else:
        kept = _without_front(_vorbis_pictures(audio))
        audio.tags[_VORBIS_PICTURE_KEY] = [
            base64.b64encode(p.write()).decode("ascii") for p in [_flac_picture(image), *kept]
        ]
    audio.save()


def _write_id3_front(tags: ID3, image: CoverImage) -> None:
    frames = tags.getall("APIC")
    tags.delall("APIC")
    kept = _without_front(frames)
    # ID3 keys APIC frames by description, so a new frame would overwrite a kept one sharing it.
    taken = {f.desc for f in kept}
    desc = next(d for d in ("", "Front cover", "Bears front cover") if d not in taken)
    for frame in [
        *kept,
        APIC(encoding=3, mime=image.mime, type=_FRONT, desc=desc, data=image.data),
    ]:
        tags.add(frame)


def _flac_picture(image: CoverImage) -> Picture:
    picture = Picture()
    picture.type = _FRONT
    picture.mime = image.mime
    picture.data = image.data
    return picture


def holds_pictures(path: Path) -> bool:
    """Whether the file's format can hold embedded pictures at all (WAV/AIFF can't, here)."""
    try:
        _picture_capable(open_audio(path, easy=False))
    except UnsupportedTagFormatError:
        return False
    return True


def has_pictures(path: Path) -> bool:
    """Whether the file holds any embedded picture at all (a back cover or booklet scan counts),
    i.e. whether `clear_pictures` would lose any art. A format that can't hold pictures (WAV/AIFF)
    has none."""
    try:
        audio = _picture_capable(open_audio(path, easy=False))
    except UnsupportedTagFormatError:
        return False
    if isinstance(audio, MP4):
        return bool(audio.tags.get("covr"))
    if isinstance(audio, MP3):
        return bool(audio.tags.getall("APIC"))
    if isinstance(audio, FLAC):
        return bool(audio.pictures)
    return any(key in audio.tags for key in (_VORBIS_PICTURE_KEY, *_LEGACY_VORBIS_KEYS))


def pictures_snapshot(path: Path) -> bytes:
    """Every embedded picture of the file (front, back, booklet, ...), as bytes that
    `restore_pictures` puts back exactly. A format that can't hold pictures has none."""
    try:
        audio = _picture_capable(open_audio(path, easy=False))
    except UnsupportedTagFormatError:
        return json.dumps({"kind": "none"}).encode()
    if isinstance(audio, MP4):
        covers = [
            {"data": _b64(bytes(c)), "format": int(c.imageformat)}
            for c in audio.tags.get("covr") or []
        ]
        snapshot: dict[str, Any] = {"kind": "mp4", "covers": covers}
    elif isinstance(audio, MP3):
        frames = [
            {
                "encoding": int(f.encoding),
                "mime": f.mime,
                "type": int(f.type),
                "desc": f.desc,
                "data": _b64(f.data),
            }  # fmt: skip
            for f in audio.tags.getall("APIC")
        ]
        snapshot = {"kind": "mp3", "frames": frames}
    elif isinstance(audio, FLAC):
        snapshot = {"kind": "flac", "pictures": [_b64(p.write()) for p in audio.pictures]}
    else:
        keys = (_VORBIS_PICTURE_KEY, *_LEGACY_VORBIS_KEYS)
        snapshot = {
            "kind": "vorbis",
            "tags": {k: list(audio.tags[k]) for k in keys if k in audio.tags},
        }
    return json.dumps(snapshot).encode()


def restore_pictures(path: Path, snapshot: bytes) -> None:
    """Make the file's embedded pictures exactly those of a `pictures_snapshot`."""
    saved = json.loads(snapshot)
    if saved["kind"] == "none":
        return
    clear_pictures(path)
    audio = _picture_capable(open_audio(path, easy=False))
    if saved["kind"] == "mp4":
        if saved["covers"]:
            audio.tags["covr"] = [
                MP4Cover(base64.b64decode(c["data"]), imageformat=c["format"])
                for c in saved["covers"]
            ]
    elif saved["kind"] == "mp3":
        for f in saved["frames"]:
            audio.tags.add(
                APIC(
                    encoding=f["encoding"],
                    mime=f["mime"],
                    type=f["type"],
                    desc=f["desc"],
                    data=base64.b64decode(f["data"]),
                )  # fmt: skip
            )
    elif saved["kind"] == "flac":
        for encoded in saved["pictures"]:
            audio.add_picture(Picture(base64.b64decode(encoded)))
    else:
        for key, values in saved["tags"].items():
            audio.tags[key] = values
    audio.save()


def copy_pictures(src: Path, dst: Path) -> None:
    """Make `dst`'s embedded pictures `src`'s: every one when both are the same kind of file,
    across formats (an MP3 replaced by a FLAC) the front cover alone. `src` without pictures
    leaves `dst` without any. A `dst` that can't hold pictures is left alone."""
    if not holds_pictures(dst):
        return
    snapshot = pictures_snapshot(src)
    if json.loads(snapshot)["kind"] == json.loads(pictures_snapshot(dst))["kind"]:
        restore_pictures(dst, snapshot)
        return
    clear_pictures(dst)
    front = find_front_cover(src)
    if front is not None:
        write_front_cover(dst, front)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def clear_pictures(path: Path) -> None:
    """Remove every embedded picture: front and back covers, booklet scans, everything."""
    audio = _picture_capable(open_audio(path, easy=False))
    if isinstance(audio, MP4):
        audio.tags.pop("covr", None)
    elif isinstance(audio, MP3):
        audio.tags.delall("APIC")
    elif isinstance(audio, FLAC):
        audio.clear_pictures()
    else:
        for key in (_VORBIS_PICTURE_KEY, *_LEGACY_VORBIS_KEYS):
            if key in audio.tags:
                del audio.tags[key]
    audio.save()


# --- Folder covers ----------------------------------------------------------------------------

# Navidrome's default CoverArtPriority ("cover.*, folder.*, front.*, embedded, external"): these
# image files beat any Embedded cover, matched case-insensitively, in this order.
FOLDER_COVER_STEMS = ("cover", "folder", "front")
_FOLDER_COVER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}


def folder_cover_files(album_dir: Path) -> list[Path]:
    """Every Folder cover file in the album folder, the one Navidrome shows first."""
    if not album_dir.is_dir():
        return []
    images = sorted(
        path
        for path in album_dir.iterdir()
        if path.suffix.lower() in _FOLDER_COVER_EXTENSIONS and path.is_file()
    )
    return [path for stem in FOLDER_COVER_STEMS for path in images if path.stem.lower() == stem]


def find_folder_cover(album_dir: Path) -> Path | None:
    """The album folder's Folder cover (the one Navidrome would show), or None when it has none
    or doesn't exist yet. Any image format counts here: Bears only writes JPEG/PNG, but it must
    still notice someone else's `folder.webp`."""
    files = folder_cover_files(album_dir)
    return files[0] if files else None


def replace_folder_cover(album_dir: Path, image: CoverImage) -> Path:
    """Make `image` the album's only Folder cover: write `cover.<ext>`, then remove every other
    Folder cover file (`folder.webp`, `Front.png`, an old `cover.jpg`, ...), so Navidrome can't
    keep showing one of those. The old ones go only once the new one is in place."""
    path = write_folder_cover(album_dir, image)
    for other in folder_cover_files(album_dir):
        if other.name != path.name:
            other.unlink(missing_ok=True)
    return path


def write_folder_cover(album_dir: Path, image: CoverImage) -> Path:
    """Write `image` as the album's Folder cover, `cover.jpg` or `cover.png` to match its bytes,
    creating the folder if needed. Atomic, so a Navidrome scan never sees half an image."""
    path = album_dir / f"cover.{image.ext}"
    atomic_write_bytes(path, image.data)
    return path


# --- Fetching a cover from a URL ------------------------------------------------------------

CoverFetcher = Callable[[str], Awaitable[bytes]]

# The size cap on any cover Bears fetches or is handed; the upload box quotes it.
MAX_COVER_MB = 20
MAX_COVER_BYTES = MAX_COVER_MB * 1024 * 1024
COVER_TOO_LARGE = f"the image is larger than {MAX_COVER_MB} MB"


async def _http_fetch(url: str) -> bytes:
    async with (
        http.client("covers") as client,
        client.stream("GET", url) as response,
    ):
        response.raise_for_status()
        data = bytearray()
        # Streamed, so an oversized image is dropped once past the cap rather than held whole.
        async for chunk in response.aiter_bytes():
            data += chunk
            if len(data) > MAX_COVER_BYTES:
                raise CoverDownloadError(COVER_TOO_LARGE)
        return bytes(data)


_fetcher: CoverFetcher | None = None


def set_cover_fetcher(fetcher: CoverFetcher | None) -> None:
    """Replace how cover URLs are fetched (tests and the smoke check stay offline this way);
    None restores real HTTP."""
    global _fetcher
    _fetcher = fetcher


async def download_cover(url: str) -> CoverImage:
    """Fetch `url` and check it holds a JPEG or PNG. Raises CoverDownloadError otherwise."""
    fetch = _fetcher or _http_fetch
    try:
        data = await fetch(url)
    except CoverDownloadError:
        raise
    except http.PrivateAddressError as exc:
        logger.warning("cover download from %s refused: %s", url, exc)
        raise CoverDownloadError(
            "Bears doesn't download covers from a local or private network address"
        ) from exc
    except Exception as exc:
        # The HTTP library's error text is for the log; the message reaches the user.
        logger.warning("cover download from %s failed: %s", url, exc)
        raise CoverDownloadError("couldn't download the cover") from exc
    if len(data) > MAX_COVER_BYTES:
        raise CoverDownloadError(COVER_TOO_LARGE)
    try:
        return CoverImage.from_bytes(data)
    except UnsupportedImageError as exc:
        raise CoverDownloadError("the cover isn't a JPEG or PNG image") from exc
