"""Read the README of a figure folder.

A README has one block per plotting script. A block starts at "- Figure:" and holds one field per
line, in English or Chinese (see FIELDS); indented lines continue the field above:

    - Figure: survival
    - Raw data: hpc1:/data/tcga/clin.h5
    - Plot data: points.csv
    - Method: patients with < 30 days of follow-up removed
      band = 95% confidence interval
    - Redraw: python plot.py

Everything outside the blocks is ignored.
"""
from __future__ import annotations

import glob
import os
import posixpath
import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .textfile import read_text

README = "README.md"

# key -> accepted labels; the first one is used in exported packages
FIELDS = {
    "figure": ("Figure", "图"),
    "raw": ("Raw data", "原始数据"),
    "model": ("Model", "模型"),
    "extraction": ("Extraction", "提取"),
    "data": ("Plot data", "绘图数据"),
    "method": ("Method", "口径"),
    "environment": ("Environment", "环境"),
    "redraw": ("Redraw", "重画"),
}
REQUIRED = ("figure", "raw", "data", "method", "redraw")

TEMPLATE = """\
- Figure: name of the picture without suffix
- Raw data: machine and full path; only the path is recorded
- Extraction: script that turns raw data into plot data (leave out if there is none)
- Plot data: files the plotting script reads
- Method: what was filtered, what n counts, what error bars show, ...
- Redraw: python plot.py"""

# In order of preference for submission
PICTURE_SUFFIXES = (".pdf", ".svg", ".eps", ".tiff", ".tif", ".png", ".jpg", ".jpeg")

_KEY_BY_LABEL = {label.lower(): key for key, labels in FIELDS.items() for label in labels}
_FIELD_LINE = re.compile(
    r"^\s?[-*]\s+\**(" + "|".join(_KEY_BY_LABEL) + r")\**\s*[:：]\**\s*(.*)$", re.IGNORECASE)
_ASIDE = r"（[^（）]*）|\([^()]*\)"
_NAME = re.compile(rf"`([^`]+)`|{_ASIDE}|([^\s,，、;；`(（]+)")
_NONE = re.compile(r"^(none\b|n/a\b|无)", re.IGNORECASE)


@dataclass(frozen=True)
class Figure:
    """One README block: a plotting script and the picture(s) it draws."""

    folder: Path
    fields: Dict[str, str]

    def __getitem__(self, key: str) -> str:
        return self.fields.get(key, "")

    @property
    def pictures(self) -> List[str]:
        """Picture names without suffix."""
        return [drop_picture_suffix(name) for name in _names(self["figure"])]

    @property
    def data(self) -> List[str]:
        """Files the script reads. Wildcards are expanded; a name that matches nothing is kept
        so that it can be reported."""
        found: List[str] = []
        for name in _names(self["data"]):
            pattern = os.path.join(glob.escape(str(self.folder)), name)
            matches = [] if (self.folder / name).is_file() else sorted(glob.glob(pattern))
            found += [os.path.relpath(m, self.folder) for m in matches] or [name]
        return list(dict.fromkeys(found))

    @property
    def command(self) -> Optional[str]:
        """The redraw command, or None when the README says "none (reason)"."""
        lines = self["redraw"].splitlines()
        first = lines[0].strip().strip("`").strip() if lines else ""
        return None if not first or _NONE.match(first) else first

    @property
    def scripts(self) -> List[str]:
        """Scripts named in the redraw command that live in this folder."""
        words = map(posixpath.normpath, split_command(self.command or ""))
        return [word for word in words if word not in self.data and self._has(word)]

    @property
    def extractors(self) -> List[str]:
        """Extraction scripts kept in this folder; those that live only on a server are skipped."""
        return [name for name in _names(self["extraction"]) if self._has(name)]

    def picture_files(self, picture: str) -> List[str]:
        """The formats that exist for one picture, best for submission first."""
        names = [picture + suffix for suffix in PICTURE_SUFFIXES]
        return [n for n in names if self._has(n)]

    @property
    def drawing(self) -> List[str]:
        """The existing files that a redraw reads or writes."""
        pictures = [f for p in self.pictures for f in self.picture_files(p)]
        return [n for n in dict.fromkeys([*self.scripts, *self.data, *pictures]) if self._has(n)]

    @property
    def files(self) -> List[str]:
        """Every existing file that belongs to this block. Only these enter the history."""
        return [n for n in dict.fromkeys([README, *self.scripts, *self.extractors, *self.drawing]) if self._has(n)]

    def draws_like(self, other: Figure) -> bool:
        """Whether both READMEs ask for the same pictures, from the same data, in the same way. The
        program in front may have moved, as in "~/envs/new/bin/python plot.py"."""
        def request(figure: Figure) -> Tuple[List[str], List[str], List[str], List[str]]:
            words = split_command(figure.command or "")
            arguments = words if "=" in "".join(words[:1]) else words[1:]
            return figure.pictures, figure.data, figure.scripts, arguments
        return request(self) == request(other)

    def _has(self, name: str) -> bool:
        return is_inside(name) and (self.folder / name).is_file()


def is_inside(name: str) -> bool:
    """Whether a file name stays within the figure folder. The interpreter in a redraw command,
    /usr/bin/python3, does not."""
    return not os.path.isabs(name) and os.path.normpath(name).split(os.sep)[0] != ".."


def read_figures(folder: Path) -> List[Figure]:
    """The blocks of a figure folder; empty when there is no README or no block."""
    path = folder / README
    if not path.is_file():
        return []
    return [Figure(folder, fields) for fields in _parse(read_text(path))]


def folder_files(figures: Iterable[Figure]) -> List[str]:
    """Every file that belongs to these blocks, each one once."""
    return list(dict.fromkeys(name for figure in figures for name in figure.files))


def field_label(key: str) -> str:
    """How messages name a field: "Raw data / 原始数据"."""
    return " / ".join(FIELDS[key])


def split_command(command: str) -> List[str]:
    try:
        return shlex.split(command)
    except ValueError:          # unbalanced quotes
        return command.split()


def drop_picture_suffix(name: str) -> str:
    stem, suffix = os.path.splitext(name)
    return stem if suffix.lower() in PICTURE_SUFFIXES else name


def _parse(text: str) -> List[Dict[str, str]]:
    blocks: List[Dict[str, str]] = []
    current: Optional[str] = None
    for line in text.splitlines():
        match = _FIELD_LINE.match(line)
        if match:
            current = _KEY_BY_LABEL[match.group(1).lower()]
            if current == "figure":
                blocks.append({})
            if blocks:
                blocks[-1][current] = match.group(2).strip()
        elif blocks and current and line[:1].isspace() and line.strip():
            blocks[-1][current] = (blocks[-1][current] + "\n" + line.strip()).strip()
        else:
            current = None
    return blocks


def _names(value: str) -> List[str]:
    """File names in a field: remarks in brackets are dropped, the rest is split at spaces and
    commas. Names that contain spaces or brackets go in backticks."""
    if _NONE.match(re.sub(_ASIDE, " ", value).strip()):
        return []
    names = [quoted or plain for quoted, plain in _NAME.findall(value)]
    return [posixpath.normpath(name) for name in names if name]
