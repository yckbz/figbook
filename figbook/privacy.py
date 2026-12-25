"""Replace absolute paths in text with RAW_DATA/<name>.

This serves two purposes: exported files do not reveal servers or home directories, and a script
that reads data outside its folder fails when it is redrawn. Replacing too much is harmless here,
missing a path is not, so every path of three or more levels goes, except system directories.
Temporary folders are not exempt: data left there will not exist the next time.
"""
from __future__ import annotations

import re
from typing import List, Tuple

PLACEHOLDER = "RAW_DATA"

_SYSTEM = r"(?!/(?:usr|bin|etc|opt|dev|System|Library|Applications)/)"
_PART = r"[^/\\\s'\"`<>|,;:，；：、（）()]+"
_UNIX = rf"(?<![\w./~\\-])(?:~/|{_SYSTEM}/{_PART}/)(?:{_PART}/)*({_PART})/?"
_WINDOWS = rf"(?<![A-Za-z])[A-Za-z]:[\\/]+(?:{_PART}[\\/]+)+({_PART})"
# A quoted path may contain spaces, so it is replaced as a whole
_QUOTED = (rf"(?P<quote>['\"])(?:~/|{_SYSTEM}/[^/'\"\n]+/|[A-Za-z]:[\\/]+)"
           r"(?:[^'\"\n]*[/\\])?([^/\\'\"\n]+)[/\\]?(?P=quote)")
_PATH = re.compile(rf"{_QUOTED}|{_UNIX}|{_WINDOWS}")


def hide_paths(text: str) -> str:
    return _PATH.sub(_placeholder, text)


def outside_paths(text: str) -> List[Tuple[int, str]]:
    """The paths that hide_paths would replace, with their line numbers."""
    return [(number, match.group(0).strip("'\""))
            for number, line in enumerate(text.splitlines(), 1)
            for match in _PATH.finditer(line)]


def _placeholder(match: "re.Match[str]") -> str:
    quote = match["quote"] or ""
    name = next(group for group in match.groups()[1:] if group)
    return f"{quote}{PLACEHOLDER}/{name}{quote}"
