"""Read plot data as tables. To support another format, write a reader and add it to _READERS."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

_NUMBER = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")


@dataclass
class Table:
    columns: List[str]
    rows: List[List[str]]
    notes: List[str] = field(default_factory=list)      # comments at the top of the file
    problem: Optional[str] = None                       # something the user has to fix


def is_table(path: Path) -> bool:
    return path.suffix.lower() in _READERS


def read_table(path: Path) -> Table:
    return _READERS[path.suffix.lower()](_read_text(path))


def is_number(text: str) -> bool:
    return bool(_NUMBER.match(text))


def _read_spaced(text: str) -> Table:
    """Columns separated by spaces, "#" for comments, and column names in the last comment.
    Without comments, a first row of words also serves as names."""
    lines = [line for line in text.splitlines() if line.strip()]
    notes = [line.lstrip("#").strip() for line in lines if line.startswith("#")]
    rows = [line.split() for line in lines if not line.startswith("#")]
    if not rows:
        return Table([], [], notes, "has no data")
    width = len(rows[0])
    if notes and len(notes[-1].split()) == width:
        return Table(notes[-1].split(), rows, notes[:-1])
    if not any(map(is_number, rows[0])) and len(rows) > 1 and any(map(is_number, rows[1])):
        return Table(rows[0], rows[1:], notes)
    numbered = [f"col{i}" for i in range(1, width + 1)]
    return Table(numbered, rows, notes,
                 f'has no column names: its last comment line must be just the {width} names, like "# x y ..."')


def _read_delimited(delimiter: str) -> Callable[[str], Table]:
    def read(text: str) -> Table:
        lines = text.splitlines(keepends=True)
        start = next((i for i, line in enumerate(lines) if not line.startswith("#")), len(lines))
        notes = [line.lstrip("#").strip() for line in lines[:start]]
        rows = [row for row in csv.reader(lines[start:], delimiter=delimiter) if row]
        if len(rows) < 2:
            return Table(rows[0] if rows else [], [], notes, "has no data")
        return Table(rows[0], rows[1:], notes)
    return read


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:          # CSV saved by Excel on Chinese Windows
        return raw.decode("gb18030", errors="replace")


_READERS: Dict[str, Callable[[str], Table]] = {
    ".csv": _read_delimited(","),
    ".tsv": _read_delimited("\t"),
    ".dat": _read_spaced,
    ".txt": _read_spaced,
}
