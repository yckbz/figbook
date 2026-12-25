"""Read text files written by people, by scripts and by Excel."""
from __future__ import annotations

from pathlib import Path

from . import FigError


def read_text(path: Path) -> str:
    """UTF-8, with or without a byte order mark, or GBK as written on Chinese Windows."""
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise FigError(f"{path} is neither UTF-8 nor GBK text; save it as UTF-8")
