"""JPEG and PNG bytes with a given pixel size in their headers, built by hand from the file
formats (JPEG: ITU T.81 markers; PNG: the IHDR chunk), so the cover-size tests don't depend on
the reader under test. Only the headers are real: the image data after them is filler."""

import struct
import zlib


def _segment(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(payload) + 2) + payload


def jpeg(width: int, height: int, *, progressive: bool = False) -> bytes:
    """A JPEG: SOI, a JFIF APP0, a quantisation table, then SOF0 (baseline) or SOF2
    (progressive)."""
    app0 = _segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    dqt = _segment(0xDB, b"\x00" + bytes(range(64)))
    sof = _segment(
        0xC2 if progressive else 0xC0,
        b"\x08" + struct.pack(">HH", height, width) + b"\x01\x01\x11\x00",
    )
    return b"\xff\xd8" + app0 + dqt + sof + b"scan data" * 10 + b"\xff\xd9"


def png(width: int, height: int) -> bytes:
    """A PNG: the signature and its IHDR chunk, then filler."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    crc = struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk + crc + b"png body" * 10
