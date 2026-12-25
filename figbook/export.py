"""Build the submission package: numbered pictures, source data, code, and a table of origins.

    figures/Fig2c.pdf           pictures named by figure number
    source_data/Fig2.xlsx       one workbook per figure, one sheet per data file
    code/Fig2c/                 script, data and README; the redraw command runs in here
    README.md                   which picture comes from which command, data and model

Everything comes from the files a picture was just redrawn from, with internal paths hidden.
"""
from __future__ import annotations

import csv
import os
import posixpath
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple

from . import FigError
from .history import History
from .names import internal_names, mentions
from .numbering import Entry, file_tag, find_figure, read_numbers
from .privacy import PLACEHOLDER, hide_paths
from .project import NUMBERS
from .record import FIELDS, README, Figure, folder_files, read_figures, split_command
from .redraw import check_all, make_picture_folders, stage
from .tables import Table, is_table, read_table
from .xlsx import Sheet, sheet_names, write_workbook

_CHINESE = re.compile("[\u4e00-\u9fff]")
_TEXT = {".md", ".py", ".r", ".m", ".jl", ".sh", ".slurm", ".csv", ".tsv", ".dat", ".txt", ".json", ".yaml", ".yml"}

_INTRODUCTION = f"""\
# Figures, source data and code

- `figures/`: the pictures, named by figure number
- `source_data/`: the plotted data, one workbook per figure and one sheet per data file
- `code/`: for each picture its plotting script, data and method. To redraw it, run the command
  below inside its folder

`{PLACEHOLDER}/` stands for the place of raw data that is not part of this package.

"""


@dataclass
class Item:
    """One README block in the package, with all the figure numbers it serves."""

    figure: Figure
    entries: List[Entry] = field(default_factory=list)

    @property
    def tag(self) -> str:
        """Fig 2a, Fig 2b and SI Fig 3 -> "Fig2ab_SIFig3"."""
        panels: Dict[str, str] = {}
        for entry in self.entries:
            title = file_tag(entry.title)
            panels[title] = panels.get(title, "") + entry.panels
        return "_".join(title + letters for title, letters in panels.items())


@dataclass(frozen=True)
class Exported:
    folder: Path
    pictures: int
    notices: List[str]      # nothing wrong, but worth a look before submission


def export(root: Path, target: Path) -> Exported:
    """Write the package to `target`, or raise with the list of everything to fix first."""
    if target.exists():
        raise FigError(f"{target} already exists; choose another folder")
    items = _collect(root)
    with tempfile.TemporaryDirectory(prefix="figbook-") as temp:
        result = check_all(root, [item.figure for item in items], drawn=Path(temp))
        if result.problems:
            raise FigError(_nothing_exported(result.problems))
        notices = result.notices + _build(root, items, Path(temp), target)
    return Exported(target, sum(len(item.entries) for item in items), notices + _notices(items, target))


def _build(root: Path, items: List[Item], drawn: Path, target: Path) -> List[str]:
    """Write everything next to the target first, so that it only ever appears complete. Returns
    what is worth a look in the source data."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".unfinished-", dir=target.parent) as temp:
        package = Path(temp, "package")
        for item in items:
            _write_code(item, package / "code" / item.tag)
            _copy_pictures(root, item, drawn, package / "figures")
        notices = _write_source_data(items, package)
        _write_table(items, package / README)
        _save_versions(root, items, target.name)
        package.rename(target)
    return notices


def _collect(root: Path) -> List[Item]:
    entries, problems = read_numbers(root)
    items: Dict[Tuple[Path, str], Item] = {}
    for entry in entries:
        try:
            figure = find_figure(root, entry)
        except LookupError as error:
            problems.append(str(error))
        else:
            items.setdefault((figure.folder, figure["figure"]), Item(figure)).entries.append(entry)
    if problems:
        raise FigError(_nothing_exported(problems))
    if not items:
        raise FigError(f"{root / NUMBERS} has no figures yet. Add one line per picture, like\n"
                       "Fig 1a = figures/survival/survival")
    return list(items.values())


def _nothing_exported(problems: List[str]) -> str:
    return "nothing exported, please fix these first\n" + "\n".join(problems)


def _write_code(item: Item, folder: Path) -> None:
    figure = item.figure
    folder.mkdir(parents=True)
    stage(figure, folder, [*figure.scripts, *figure.extractors, *figure.data])
    for empty in make_picture_folders(figure, folder):
        (empty / ".gitkeep").touch()        # git and some archives drop empty folders
    fields = {**figure.fields, "redraw": _portable_command(figure)}
    lines = [f"- {labels[0]}: {fields[key]}".replace("\n", "\n  ")
             for key, labels in FIELDS.items() if fields.get(key)]
    (folder / README).write_text(hide_paths("\n".join(lines)) + "\n", encoding="utf-8")


def _portable_command(figure: Figure) -> str:
    """The redraw command with "/home/ann/envs/plot/bin/python" reduced to "python"."""
    program = (split_command(figure.command or "") or [""])[0]
    if posixpath.normpath(program) in figure.scripts:
        return figure["redraw"]
    return re.sub(r"""^(`?)("[^"]*[/\\]|'[^']*[/\\]|\S*[/\\])([^/\\\s"']+)["']?""", r"\1\3", figure["redraw"])


def _copy_pictures(root: Path, item: Item, drawn: Path, folder: Path) -> None:
    """The best format of each picture, as drawn a moment ago. Hand-made ones are taken as kept."""
    folder.mkdir(exist_ok=True)
    source = drawn / os.path.relpath(item.figure.folder, root) if item.figure.command else item.figure.folder
    for entry in item.entries:
        picture = os.path.relpath(root / entry.picture, item.figure.folder)
        best = Figure(source, item.figure.fields).picture_files(picture)[0]
        shutil.copyfile(source / best, folder / (entry.tag + os.path.splitext(best)[1]))


def _write_source_data(items: List[Item], package: Path) -> List[str]:
    # figure -> data file in the project -> its panels and its copy in the package
    books: Dict[str, Dict[Path, Tuple[str, Path]]] = {}
    for item in items:
        for entry in item.entries:
            book = books.setdefault(file_tag(entry.title), {})
            for name in filter(lambda name: is_table(Path(name)), item.figure.data):
                panels, _ = book.get(item.figure.folder / name, ("", None))
                panels += "".join(p for p in entry.panels if p not in panels)
                book[item.figure.folder / name] = panels, package / "code" / item.tag / name
    (package / "source_data").mkdir()
    return [notice for title, files in books.items() if files
            for notice in _write_book(package / "source_data", title, list(files.values()))]


def _write_book(folder: Path, title: str, files: List[Tuple[str, Path]]) -> List[str]:
    names = sheet_names(["Contents", *(f"{panels} {path.stem}".strip() for panels, path in files)])[1:]
    contents = Sheet("Contents", ["Sheet", "Panels", "Data file", "Notes"], [])
    sheets = [contents]
    for name, (panels, path) in zip(names, files):
        table = read_table(path)
        sheet = Sheet(name, table.columns, table.rows)
        if sheet.fits:
            sheets.append(sheet)
        else:
            name = f"{title}_{name.replace(' ', '_')}.csv"
            _write_csv(folder / name, table)
        contents.rows.append([name, ",".join(panels), path.name, "\n".join(table.notes)])
    write_workbook(folder / f"{title}.xlsx", sheets)
    return [f'source_data/{title}.xlsx, sheet "{sheet.name}": column "{column}" is stored as text because of '
            + ", ".join(f'"{value}"' for value in values[:3])
            for sheet in sheets[1:] for column, values in sheet.strays().items()]


def _write_csv(path: Path, table: Table) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        csv.writer(file).writerows([table.columns, *table.rows])


def _write_table(items: List[Item], path: Path) -> None:
    lines = ["| Figure | Folder | Redraw | Plot data | Raw data | Model |", "|---|---|---|---|---|---|"]
    for item in items:
        figure = item.figure
        for entry in item.entries:
            command = _portable_command(figure).splitlines()[0].strip("`")
            cells = [entry.label, f"code/{item.tag}", f"`{command}`" if figure.command else command,
                     ", ".join(figure.data), figure["raw"], figure["model"]]
            lines.append("| " + " | ".join(re.sub(r"\s*\n\s*", " ", cell).replace("|", "\\|") for cell in cells) + " |")
    path.write_text(_INTRODUCTION + hide_paths("\n".join(lines)) + "\n", encoding="utf-8")


def _save_versions(root: Path, items: List[Item], name: str) -> None:
    """Whatever is submitted can be found again later."""
    history = History(root)
    for folder in dict.fromkeys(item.figure.folder for item in items):
        history.save(folder, folder_files(read_figures(folder)), f"exported in {name}")
    history.mark(f"export-{file_tag(name) or 'package'}")


def _notices(items: List[Item], target: Path) -> List[str]:
    notices = [f"{name} is not a table, so it is only in code/{item.tag} and not in an Excel file"
               for item in items for name in item.figure.data if not is_table(Path(name)) and not name.endswith(".py")]
    names = {name for item in items for name in _names_in(item.figure)}
    chinese: List[str] = []
    places: Dict[str, List[str]] = {}
    for path in sorted(target.rglob("*")):
        if path.suffix.lower() in _TEXT:
            where, text = path.relative_to(target).as_posix(), path.read_text(encoding="utf-8", errors="ignore")
            if _CHINESE.search(text):
                chinese.append(where)
            for name, line in mentions(names, text):
                places.setdefault(name, []).append(f"{where} line {line}")
    notices += [f'"{name}" may be the name of a server or account: ' + ", ".join(found[:3])
                + (f", and {len(found) - 3} more" if len(found) > 3 else "") for name, found in sorted(places.items())]
    if chinese:
        notices.append(f"{len(chinese)} files contain Chinese text, which journals may want in English: "
                       + ", ".join(chinese[:3]) + (", ..." if len(chinese) > 3 else ""))
    return notices


def _names_in(figure: Figure) -> Set[str]:
    """Server and account names, from the files as they are in the project, with all paths."""
    found: Set[str] = set()
    for path in (figure.folder / name for name in figure.files if Path(name).suffix.lower() in _TEXT):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if is_table(path):          # can be large, and only comments mention servers
            text = "\n".join(line for line in text.splitlines() if line.startswith("#"))
        found |= internal_names(text)
    return found
