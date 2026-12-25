"""Test helpers: write PNG files and plotting scripts that need nothing but Python."""
import struct
import zlib


def png(rows, note=""):
    """A grey PNG from rows of 0-255 values."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    header = struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, 0, 0, 0, 0)
    text = chunk(b"tEXt", b"Comment\0" + note.encode("latin-1")) if note else b""
    pixels = zlib.compress(b"".join(b"\0" + bytes(row) for row in rows))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + text + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")
