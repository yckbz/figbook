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
_NUMBERED = r"(?P<numbered>[A-Za-z][A-Za-z_-]*\d+)(?![\w/-])"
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
# Words that stand in these places without being a name: "server:/data/x", "python3 /data/x.py".
# There are none for "user", because what stands in front of an "@" is always an account.
_ORDINARY = {"host": re.compile(r"server|cluster|local|localhost|unknown", re.IGNORECASE),
             "numbered": re.compile(r"python[23]|pip[23]|md5|sha(?:1|224|256|384|512)|bzip2", re.IGNORECASE)}


def internal_names(text: str) -> Set[str]:
    """Names of servers and accounts, learned from "hpc1:/data/x", "ssh ann@hpc1" and the like."""
    found = {item for place in _PLACES for match in place.finditer(text) for item in match.groupdict("").items()}
    return {name for group, name in found
            if len(name) > 2 and not (group in _ORDINARY and _ORDINARY[group].fullmatch(name))}


def mentions(names: Iterable[str], text: str) -> Iterator[Tuple[str, int]]:
    """Each line that has one of the names as a word of its own."""
    words = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
    if not words:
        return
    word = re.compile(rf"(?<![A-Za-z0-9])(?:{words})(?![A-Za-z0-9])")
    if word.search(text):
        for number, line in enumerate(text.splitlines(), 1):
            yield from ((name, number) for name in dict.fromkeys(word.findall(line)))
