"""Read figures.txt, the table of figure numbers.

One line per picture; "#" starts a comment:

    Fig 2c   = data/fes/fes_energy
    Fig 4c,d = data/cs/profiles        # one picture, two panels
    SI Fig 9 = data/parity/parity150
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from . import FigError
from .project import NUMBERS
from .record import FIELDS, README, Figure, drop_picture_suffix, read_figures
from .textfile import read_text

# Up to the last digit is the figure, letters after it are panels. A label without digits
# ("Graphical abstract") is a figure without panels.
_LABEL = re.compile(r"^(?P<title>.*\d)\s*(?P<panels>[A-Za-z](?:\s*[,，–-]?\s*[A-Za-z])*)?$")

# The usual ways to write a figure or supplementary figure. Any other title, such as "Extended Data
# Fig. 1", only equals itself.
_TITLE = re.compile(r"^(?P<supplementary>SI|Supp(?:l(?:ement(?:ary|al))?)?\.?|补充)?\s*"
                    r"(?:Fig(?:ure|\.)?|图)\s*(?P<s>S(?=\d))?(?P<number>\d.*)$", re.IGNORECASE)


@dataclass(frozen=True)
class Entry:
    """One line of figures.txt."""

    line: int
    title: str              # "Fig 4"
    panels: str             # "cd", or "" for the whole figure
    picture: str            # path relative to the project root, without suffix

    @property
    def label(self) -> str:
        return self.title + ",".join(self.panels)

    @property
    def tag(self) -> str:
        """The label as part of a file name: "Fig4cd"."""
        return file_tag(self.title) + self.panels


def file_tag(title: str) -> str:
    """"SI Fig. 9" -> "SIFig9"; "Fig 3.1", as in a thesis, -> "Fig3-1"."""
    return re.sub(r"[^\w-]", "", re.sub(r"(?<=\d)\.(?=\d)", "-", title))


def read_numbers(root: Path) -> Tuple[List[Entry], List[str]]:
    """The entries of figures.txt, and the lines that are unreadable or used twice."""
    path = root / NUMBERS
    if not path.is_file():
        return [], []
    try:
        text = read_text(path)
    except FigError as error:
        return [], [str(error)]
    entries: List[Entry] = []
    problems: List[str] = []
    taken: Dict[Tuple[str, str], int] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*", "", raw).strip()
        if not line:
            continue
        label, equals, picture = (part.strip() for part in line.partition("="))
        if not (equals and label and picture):
            problems.append(f'{NUMBERS} line {number} is not "number = path of the picture": {raw.strip()}')
            continue
        entry = Entry(number, *_split_label(label), os.path.normpath(drop_picture_suffix(picture)))
        slots = _slots(entry.title, entry.panels)
        clash = next((taken[slot] for slot in slots if slot in taken), None)
        if clash:
            problems.append(f"{NUMBERS} line {number}: {entry.label} is already used on line {clash}")
            continue
        taken.update(dict.fromkeys(slots, number))
        entries.append(entry)
    return entries, problems


def find_figure(root: Path, entry: Entry) -> Figure:
    """The README block behind an entry. Raises LookupError with a message for the user."""
    folder = (root / entry.picture).parent
    while folder != root and root in folder.parents and not (folder / README).is_file():
        folder = folder.parent
    name = os.path.relpath(root / entry.picture, folder)
    for figure in read_figures(folder):
        if name in figure.pictures:
            return figure
    readme = os.path.relpath(folder / README, root)
    raise LookupError(f"{NUMBERS} line {entry.line}: {entry.picture} is not registered "
                      f'({readme} has no "- {FIELDS["figure"][0]}: {name}")')


def find_entries(root: Path, folder: Path) -> List[Entry]:
    """The entries whose pictures are in one figure folder."""
    pictures = {os.path.relpath(folder / p, root) for f in read_figures(folder) for p in f.pictures}
    return [entry for entry in read_numbers(root)[0] if entry.picture in pictures]


def find_number(root: Path, label: str) -> Entry:
    """The entry for a label in any spelling; one panel is enough to find a picture with several.
    Raises LookupError with a message for the user."""
    entries, _ = read_numbers(root)
    title, panels = _split_label(label)
    for spelled in (str, _common_title):    # as it is in figures.txt, then in other usual ways
        wanted = set(_slots(spelled(title), panels))
        found = [e for e in entries if wanted <= set(_slots(spelled(e.title), e.panels))]
        if len(found) > 1:
            raise LookupError(f"{label} can be {' or '.join(e.label for e in found)} in {NUMBERS}; use one of these")
        if found:
            return found[0]
    known = ", ".join(entry.label for entry in entries) or "nothing yet"
    raise LookupError(f"{label} is neither a figure folder nor a number in {NUMBERS} (it has {known})")


def _split_label(label: str) -> Tuple[str, str]:
    label = " ".join(label.split())
    match = _LABEL.match(label)
    return (match["title"], _expand(match["panels"] or "")) if match else (label, "")


def _expand(panels: str) -> str:
    """"c,d" -> "cd"; "c-e" -> "cde"."""
    panels = re.sub(r"[\s,，]", "", panels).replace("–", "-")
    return re.sub(r"([A-Za-z])-([A-Za-z])",
                  lambda m: "".join(map(chr, range(ord(m[1]), ord(m[2]) + 1))), panels)


def _slots(title: str, panels: str) -> List[Tuple[str, str]]:
    """What a label occupies, independent of dots, spaces and case: "Fig. 2A" and "fig 2a" are the same."""
    return [(file_tag(title).lower(), panel.lower()) for panel in panels or [""]]


def _common_title(title: str) -> str:
    """One title for those that usually mean the same: "Supplementary Fig. 3", "Fig S3" and "补充图 3"
    are all "SI Fig 3". Only for looking up; figures.txt may tell "Fig 1" from "图 1"."""
    match = _TITLE.match(title)
    if not match:
        return title
    return ("SI Fig " if match["supplementary"] or match["s"] else "Fig ") + match["number"]
