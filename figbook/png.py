"""Compare what two PNG files show, without an imaging library."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Tuple

_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PICTURE_CHUNKS = (b"IHDR", b"PLTE", b"tRNS")


def same_picture(a: Path, b: Path) -> bool:
    """True when size, colours and every pixel agree. Dates, software names and other metadata
    do not count."""
    return _content(a) == _content(b)


def _content(path: Path) -> Tuple[bytes, bytes]:
    raw = path.read_bytes()
    if not raw.startswith(_SIGNATURE):
        return b"", raw                 # not really a PNG: compare the bytes as they are
    header, pixels, position = b"", b"", len(_SIGNATURE)
    while position + 8 <= len(raw):
        length, kind = struct.unpack(">I4s", raw[position:position + 8])
        body = raw[position + 8:position + 8 + length]
        if kind in _PICTURE_CHUNKS:
            header += body
        elif kind == b"IDAT":
            pixels += body
        position += length + 12
    try:
        return header, zlib.decompress(pixels)
    except zlib.error:                  # damaged, so it equals no other picture
        return b"", raw
