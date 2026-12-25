"""Read plot data as tables. To support another format, write a reader and add it to _READERS."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import FigError
from .textfile import read_text

_NUMBER = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")
_TYPESET_MINUS = "\u2212"


@dataclass
class Table:
    columns: List[str]
    rows: List[List[str]]
    notes: List[str] = field(default_factory=list)      # comments other than the column names
    problem: Optional[str] = None                       # something the user has to fix


def is_table(path: Path) -> bool:
    return path.suffix.lower() in _READERS


def read_table(path: Path) -> Table:
    try:
        text = read_text(path)
    except FigError:
        return Table([], [], [], "is neither UTF-8 nor GBK text; save it as UTF-8")
    return _READERS[path.suffix.lower()](text)


def is_number(text: str) -> bool:
    return bool(_NUMBER.match(text.strip()))


def _read_spaced(text: str) -> Table:
    """Columns separated by spaces, "#" for comments. The comment line right above the data holds the
    column names; without comments, a first row of words also does."""
    lines = [line for line in text.splitlines() if line.strip()]
    above, body = _split_comments(lines)
    if body and _is_comma_separated(body[0]):
        return _read_delimited(",")(text)
    rows = [_cells(line.split()) for line in body if not line.startswith("#")]
    below = [_comment(line) for line in body if line.startswith("#")]
    if above and rows and len(above[-1].split()) == len(rows[0]):
        return Table(above[-1].split(), rows, above[:-1] + below)
    if len(rows) > 1 and not any(map(is_number, rows[0])) and any(map(is_number, rows[1])):
        return Table(rows[0], rows[1:], above + below)
    return _nameless(rows, above + below, 'the comment line right above the data must be just the {} names, '
                                          'like "# x y ..."')


def _read_delimited(delimiter: str) -> Callable[[str], Table]:
    def read(text: str) -> Table:
        """The first row holds the column names, or the comment line right above it does when it is
        a row of data, as in files written by numpy.savetxt."""
        above, body = _split_comments(text.splitlines(keepends=True))
        spaced = _cells(body[0].split()) if body and delimiter not in body[0] else []
        if len(spaced) > 1 and all(map(is_number, spaced)):
            return _read_spaced(text)
        lines_read = [_cells(row) for row in csv.reader(body, delimiter=delimiter) if row]
        rows = [row for row in lines_read if not row[0].startswith("# ")]
        below = [_comment(delimiter.join(row)) for row in lines_read if row[0].startswith("# ")]
        names = [name.strip() for name in above[-1].split(delimiter)] if above else []
        if rows and _names_columns(names, rows[0]):
            return Table(names, rows, above[:-1] + below)
        if len(rows) > 1 and not all(map(_is_value, rows[0])):
            return Table(rows[0], rows[1:], above + below)
        return _nameless(rows, above + below, "add a row with the {} names above the first row of data")
    return read


def _cells(row: List[str]) -> List[str]:
    """Numbers copied from a manuscript can have the minus sign of typeset text, which neither Excel
    nor most programs accept. They get an ordinary one; any other text stays as it is."""
    return [cell if _TYPESET_MINUS not in cell or not is_number(cell.replace(_TYPESET_MINUS, "-"))
            else cell.replace(_TYPESET_MINUS, "-") for cell in row]


def _names_columns(names: List[str], first: List[str]) -> bool:
    """Whether a comment names the columns of a CSV, so that its first row is data. A first row with
    only some numbers can be either, "gene,2019" or "c1,0.5"; then the comment must be single words."""
    if len(names) != len(first):
        return False
    return all(map(_is_value, first)) or any(map(is_number, first)) and not any(" " in name for name in names)


def _split_comments(lines: List[str]) -> Tuple[List[str], List[str]]:
    """The text of the comment lines at the top, and all lines from the first one with data on."""
    start = next((i for i, line in enumerate(lines) if line.strip() and not line.startswith("#")), len(lines))
    return [_comment(line) for line in lines[:start] if line.strip()], lines[start:]


def _comment(line: str) -> str:
    return line.lstrip("#").strip()


def _is_comma_separated(line: str) -> bool:
    """"1,2" and "1, 2", but not "CO,H2 1,5"."""
    cells = [cell.strip() for cell in line.split(",")]
    return len(cells) > 1 and all(len(cell.split()) == 1 for cell in cells)


def _is_value(text: str) -> bool:
    return is_number(text) or text.strip().lower().lstrip("+-") in ("nan", "inf")


def _nameless(rows: List[List[str]], notes: List[str], advice: str) -> Table:
    if not rows or len(rows) == 1 and not any(map(_is_value, rows[0])):
        return Table(rows[0] if rows else [], [], notes, "has no data")
    width = len(rows[0])
    return Table([f"col{i}" for i in range(1, width + 1)], rows, notes,
                 f"has no column names: {advice.format(width)}")


_READERS: Dict[str, Callable[[str], Table]] = {
    ".csv": _read_delimited(","),
    ".tsv": _read_delimited("\t"),
    ".dat": _read_spaced,
    ".txt": _read_spaced,
}
