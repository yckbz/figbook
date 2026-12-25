"""Write Excel workbooks with the standard library.

Text stays text: gene names such as SEPT1, codes such as 007 and long identifiers are not turned
into dates or numbers. A column holds numbers only when every value in it is one.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence
from xml.sax.saxutils import escape, quoteattr

MAX_ROWS = 1_048_576
MAX_COLUMNS = 16_384

_NUMBER = re.compile(r"^[-+]?(?=\.?\d)(0|[1-9]\d{0,14})?(\.\d*)?([eE][-+]?\d+)?$")
_CODE = re.compile(r"^\d{2,}[eE]\d+$")                  # 2310009E13 is a clone, not a number
_MISSING = {"", "na", "nan", "n/a", "null", "none", "inf", "+inf", "-inf"}
_NOT_IN_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")
_NOT_IN_NAMES = re.compile(r"[\[\]:*?/\\]")

_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_RELATIONS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_CONTENT = "application/vnd.openxmlformats-officedocument.spreadsheetml"


@dataclass
class Sheet:
    name: str
    columns: List[str]
    rows: List[List[str]]

    @property
    def fits(self) -> bool:
        return len(self.rows) < MAX_ROWS and len(self.columns) <= MAX_COLUMNS

    def values(self, index: int) -> List[str]:
        """What a column holds, missing values left out."""
        cells = (row[index].strip() for row in self.rows if index < len(row))
        return [cell for cell in cells if cell.lower() not in _MISSING]

    def strays(self) -> Dict[str, List[str]]:
        """Columns that look like numbers but are written as text because of a few other values."""
        found = {}
        for index, name in enumerate(self.columns):
            values = self.values(index)
            others = [value for value in values if not _is_number(value)]
            if 0 < len(others) < len(values) / 2:
                found[name] = list(dict.fromkeys(others))
        return found


def write_workbook(path: Path, sheets: Sequence[Sheet]) -> None:
    names = sheet_names([sheet.name for sheet in sheets])
    numbers = range(1, len(sheets) + 1)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("[Content_Types].xml", _XML + (
            f'<Types xmlns="{_PACKAGE}/content-types">'
            f'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{_CONTENT}.sheet.main+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="{_CONTENT}.worksheet+xml"/>'
                      for n in numbers) + "</Types>"))
        book.writestr("_rels/.rels", _relationships({"rId1": ("officeDocument", "xl/workbook.xml")}))
        book.writestr("xl/_rels/workbook.xml.rels", _relationships(
            {f"rId{n}": ("worksheet", f"worksheets/sheet{n}.xml") for n in numbers}))
        book.writestr("xl/workbook.xml", _XML + (
            f'<workbook xmlns="{_MAIN}" xmlns:r="{_RELATIONS}"><sheets>'
            + "".join(f'<sheet name={quoteattr(name)} sheetId="{n}" r:id="rId{n}"/>' for n, name in zip(numbers, names))
            + "</sheets></workbook>"))
        for n, sheet in zip(numbers, sheets):
            with book.open(f"xl/worksheets/sheet{n}.xml", "w", force_zip64=True) as part:
                part.write(f'{_XML}<worksheet xmlns="{_MAIN}"><sheetData>'.encode())
                for row in _rows(sheet):
                    part.write(row.encode("utf-8"))
                part.write(b"</sheetData></worksheet>")


def _rows(sheet: Sheet) -> Iterator[str]:
    letters = [_column_letters(i) for i in range(max([len(sheet.columns), *map(len, sheet.rows)]))]
    numeric = [bool(values) and all(map(_is_number, values)) for values in map(sheet.values, range(len(letters)))]
    yield _row(1, [_text(letters[i], 1, name) for i, name in enumerate(sheet.columns)])
    for number, row in enumerate(sheet.rows, 2):
        yield _row(number, [(numeric[i] and _number(letters[i], number, value)) or _text(letters[i], number, value)
                            for i, value in enumerate(row) if value != ""])


def _row(number: int, cells: List[str]) -> str:
    return f'<row r="{number}">{"".join(cells)}</row>'


def _text(column: str, row: int, value: str) -> str:
    value = escape(_NOT_IN_XML.sub("", value))
    return f'<c r="{column}{row}" t="inlineStr"><is><t xml:space="preserve">{value}</t></is></c>'


def _number(column: str, row: int, value: str) -> Optional[str]:
    if value.strip().lower() in _MISSING:
        return None
    exact = str(int(value)) if value.lstrip("+-").isdigit() else repr(float(value))
    return f'<c r="{column}{row}"><v>{exact}</v></c>'


def _is_number(value: str) -> bool:
    return bool(_NUMBER.match(value)) and not _CODE.match(value) and abs(float(value)) != float("inf")


def _column_letters(index: int) -> str:
    letters = ""
    while index >= 0:
        letters = chr(ord("A") + index % 26) + letters
        index = index // 26 - 1
    return letters


def sheet_names(names: Sequence[str]) -> List[str]:
    """Names that Excel accepts: at most 31 characters, no special ones, no two alike. Names that
    are acceptable already are returned as they are."""
    accepted: List[str] = []
    for name in names:
        base = _NOT_IN_NAMES.sub("_", name)[:31].strip("' ") or "Sheet"
        candidate, count = base, 1
        while candidate.lower() in (other.lower() for other in accepted):
            count += 1
            candidate = f"{base[:28]}_{count}"
        accepted.append(candidate)
    return accepted


def _relationships(targets: Dict[str, "tuple[str, str]"]) -> str:
    return _XML + f'<Relationships xmlns="{_PACKAGE}/relationships">' + "".join(
        f'<Relationship Id="{key}" Type="{_RELATIONS}/{kind}" Target="{target}"/>'
        for key, (kind, target) in targets.items()) + "</Relationships>"
