"""Test helper: read a workbook back, independently of the code that writes it."""
import re
import xml.etree.ElementTree as ET
import zipfile

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_workbook(path):
    """{sheet name: rows}, with numbers as float and everything else as str."""
    with zipfile.ZipFile(path) as book:
        names = [s.get("name") for s in ET.fromstring(book.read("xl/workbook.xml")).iterfind("m:sheets/m:sheet", _NS)]
        return {name: _rows(ET.fromstring(book.read(f"xl/worksheets/sheet{n}.xml")))
                for n, name in enumerate(names, 1)}


def _rows(sheet):
    rows = []
    for row in sheet.iterfind("m:sheetData/m:row", _NS):
        cells = {}
        for cell in row.iterfind("m:c", _NS):
            column = re.match("[A-Z]+", cell.get("r")).group()
            text = cell.find("m:is/m:t", _NS)
            cells[column] = float(cell.find("m:v", _NS).text) if text is None else (text.text or "")
        rows.append(cells)
    return rows
