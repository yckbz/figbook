"""Compare what two PNG files show, without an imaging library."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Iterator, Tuple

_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PICTURE_CHUNKS = (b"IHDR", b"PLTE", b"tRNS")


def same_picture(a: Path, b: Path) -> bool:
    """True when size, colours and every pixel agree. Dates, software names and other metadata
    do not count."""
    return _content(a) == _content(b)


def software_change(kept: Path, redrawn: Path) -> str:
    """"Matplotlib 3.9.4, now Matplotlib 3.11.2", or "" when it is the same or unknown."""
    before, now = _software(kept), _software(redrawn)
    return f"{before}, now {now}" if before and now and before != now else ""


def _software(path: Path) -> str:
    """Matplotlib writes "Matplotlib version3.9.4, https://matplotlib.org/"."""
    for kind, body in _chunks(path.read_bytes()):
        if kind == b"tEXt" and body.startswith(b"Software\0"):
            return body[9:].decode("latin-1").split(",")[0].replace(" version", " ")
    return ""


def _content(path: Path) -> Tuple[bytes, bytes]:
    raw = path.read_bytes()
    if not raw.startswith(_SIGNATURE):
        return b"", raw                 # not really a PNG: compare the bytes as they are
    header, pixels = b"", b""
    for kind, body in _chunks(raw):
        if kind in _PICTURE_CHUNKS:
            header += body
        elif kind == b"IDAT":
            pixels += body
    try:
        return header, zlib.decompress(pixels)
    except zlib.error:                  # damaged, so it equals no other picture
        return b"", raw


def _chunks(raw: bytes) -> Iterator[Tuple[bytes, bytes]]:
    position = len(_SIGNATURE) if raw.startswith(_SIGNATURE) else len(raw)
    while position + 8 <= len(raw):
        length, kind = struct.unpack(">I4s", raw[position:position + 8])
        yield kind, raw[position + 8:position + 8 + length]
        position += length + 12
