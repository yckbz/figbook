"""Find names of servers and accounts that a text mentions.

Paths are hidden automatically (privacy.py), but a name on its own cannot be: nothing tells the
server "hpc1" from the sample "Cu52", or an account called "fit" from the word, and replacing the
wrong one breaks a script. So names are only learned where they can hardly be anything else, and
wherever they turn up again the user is told.
"""
from __future__ import annotations

import re
from typing import Iterable, Iterator, Set, Tuple

_USER = r"(?:(?P<user>[A-Za-z][\w.-]*)@)?"
_HOST = r"(?P<host>[A-Za-z][\w.-]*\w)"
_NUMBERED = r"(?P<host>[A-Za-z][A-Za-z_-]*\d+)(?![\w/-])"
_START = r"(?<![\w.@$}/\\)\]-])"
_PATH = r"(?=(?:~|/[\w.@+-]+)/)"
_PLACES = [re.compile(pattern) for pattern in (
    rf"{_START}{_USER}{_HOST}[:：]{_PATH}",                                     # hpc1:/data/x
    rf"\b(?:scp|rsync)\b[^\n]*?\s{_USER}{_HOST}:",                             # scp ann@hpc1:run/x .
    rf"\b(?:ssh|sftp)\s(?:-\w\s+(?:\d+\s+)?)*{_USER}{_HOST}",                  # ssh -p 22 hpc1
    rf"{_START}(?P<user>[A-Za-z][\w.-]*)@(?P<host>(?:[\w-]+\.)+(?:edu|com|org|net|gov|ac|cn|local)(?:\.[a-z]{{2}})?)\b",
    rf"{_START}{_NUMBERED}\s*(?:上的?)?\s*{_PATH}",                             # hpc1 /data/x
    rf"(?i:服务器|集群|超算|\bserver|\bhostname)\s*[:：=]?\s*['\"]?{_NUMBERED}",
)]


def internal_names(text: str) -> Set[str]:
    """Names of servers and accounts, learned from "hpc1:/data/x", "ssh ann@hpc1" and the like."""
    found = {name for place in _PLACES for match in place.finditer(text) for name in match.groupdict().values()}
    return {name for name in found if name and len(name) > 2}


def mentions(names: Iterable[str], text: str) -> Iterator[Tuple[str, int]]:
    """Each line that has one of the names as a word of its own."""
    words = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
    if not words:
        return
    word = re.compile(rf"(?<![A-Za-z0-9])(?:{words})(?![A-Za-z0-9])")
    if word.search(text):
        for number, line in enumerate(text.splitlines(), 1):
            yield from ((name, number) for name in dict.fromkeys(word.findall(line)))
