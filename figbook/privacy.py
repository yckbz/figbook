"""Replace absolute paths in text with RAW_DATA/<name>.

This serves two purposes: exported files do not reveal servers or home directories, and a script
that reads data outside its folder fails when it is redrawn.

A slash is also division, a unit, or part of a relative path, and changing those breaks scripts and
labels. So this first finds everything that looks like a path and then judges it by what stands in
front of it (_is_path). Where that leaves a doubt, only the usual homes of data are hidden.
Temporary folders are not exempt: data left there will not exist the next time.
"""
from __future__ import annotations

import re
from typing import Iterator, List, Tuple

PLACEHOLDER = "RAW_DATA"

# "hpc1:" or "ann@login.hpc.edu:" in front of a path, but not the variable in $PATH:/home/ann/bin
_HOST = r"(?:(?<![A-Za-z0-9_.@$}-])(?:[A-Za-z0-9_.-]+@)?[A-Za-z0-9_.-]+[:：])?"
_NAME = r"[^/\\\s'\"`<>|,;:，；：、（）()]+"
# After these a slash only continues something: a/b/c, ../a/b, {folder}/a/b, */a/b. It is part of the
# search and not of _is_path, because judging every slash of a long line on its own takes forever.
_CONTINUED = r"(?<![A-Za-z0-9_./~\\}*?])"
_PLAIN = (rf"{_HOST}(?P<plain>{_CONTINUED}(?:~|/[\w.@+-]+)/(?:{_NAME}/+){{0,40}}{_NAME}"
          rf"|(?<![A-Za-z])[A-Za-z]:[\\/]+(?:{_NAME}[\\/]+)+{_NAME})/?")
# A quoted path may contain spaces, so it is taken as a whole
_QUOTED = (rf"(?P<quote>['\"]){_HOST}(?P<quoted>(?:(?:~|/[^/'\"=\n]+)/|[A-Za-z]:[\\/]+[^/\\'\"\n]+[\\/])"
           r"(?:[^'\"\n]*[\\/])?[^/\\'\"\n]+)[\\/]*(?P=quote)")
_CANDIDATE = re.compile(rf"{_QUOTED}|{_PLAIN}")

_SYSTEM = re.compile(r"usr|bin|etc|opt|dev|System|Library|Applications")
_HOMES = re.compile(r"~|[A-Z]:|home|Users|public\d*|scratch\d*|lustre\d*|gpfs\d*|mnt|media|Volumes", re.IGNORECASE)
_SHARED = re.compile(r"data\d*|work|share", re.IGNORECASE)          # could be variables: (a - b)/data/n

# A path can start after these, after white space and at the start of the text
_BEFORE_PATH = "=([{,;:<>|&@!#，。；：、（【“‘《"
# An opening quote, perhaps of an f-string. After a name or bracket it closes: "$DIR"/a/b
_OPENING_QUOTE = re.compile(r"(?:^|[^A-Za-z0-9_)\]}])[rbfuRBFU]{0,2}$")
_SUBSCRIPT = re.compile(r"[\w)\]]\[[rbfuRBFU]{0,2}$")               # file["/group/dataset"] in HDF5


def hide_paths(text: str) -> str:
    pieces, position = [], 0
    for match in _paths(text):
        pieces += [text[position:match.start()], _hidden(match)]
        position = match.end()
    return "".join([*pieces, text[position:]])


def hide_paths_in_bytes(raw: bytes) -> bytes:
    """The same for the content of a file. Binary files are returned as they are."""
    if b"\0" in raw or not (b"/" in raw or b"\\" in raw):
        return raw
    for encoding in ("utf-8", "gb18030"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if text.encode(encoding) == raw:
            return hide_paths(text).encode(encoding)
    return hide_paths(raw.decode("latin-1")).encode("latin-1")      # keeps every byte


def outside_paths(text: str) -> List[Tuple[int, str]]:
    """The paths that hide_paths would replace, with their line numbers."""
    return [(number, match["quoted"] or match["plain"])
            for number, line in enumerate(text.splitlines(), 1)
            for match in _paths(line)]


def _paths(text: str) -> Iterator["re.Match[str]"]:
    match = _CANDIDATE.search(text)
    while match:
        found = _is_path(match)
        if found:
            yield match
        # What is not a path may still contain one further on
        match = _CANDIDATE.search(text, match.end() if found else match.start() + 1)


def _is_path(match: "re.Match[str]") -> bool:
    text, start = match.string, match.start("quoted" if match["quote"] else "plain")
    root = re.split(r"[/\\]", text[start:match.end()].lstrip("/"), maxsplit=1)[0]
    if _SYSTEM.fullmatch(root):
        return False
    before = text[max(0, start - 1):start]
    if before and before in "'\"`":
        certain = _opens_string(text, start - 1)
    else:
        certain = not before or before.isspace() or before in _BEFORE_PATH
    return bool(certain or _HOMES.fullmatch(root) or not before.isascii() and _SHARED.fullmatch(root))


def _opens_string(text: str, quote: int) -> bool:
    """Whether the quote at this position opens a string that can be a path."""
    before = text[max(0, quote - 4):quote]
    return bool(_OPENING_QUOTE.search(before)) and not _SUBSCRIPT.search(before)


def _hidden(match: "re.Match[str]") -> str:
    quote = match["quote"] or ""
    *folders, name = re.split(r"[/\\]+", match["quoted"] or match["plain"])
    if folders[-1].lower() in ("home", "users"):
        return quote + PLACEHOLDER + re.sub(r"^[\w.-]+", "", name, flags=re.ASCII) + quote     # a user name
    return f"{quote}{PLACEHOLDER}/{name}{quote}"
