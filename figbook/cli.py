"""The command line: turns arguments into calls and results into sentences."""
from __future__ import annotations

import argparse
import datetime
import os
import shlex
import sys
from pathlib import Path
from typing import List, Optional

from . import FigError
from .export import export
from .history import History
from .numbering import find_figure, find_number, read_numbers
from .project import EXPORTS, NUMBERS, find_root
from .save import Saved, fetch, save


def main(arguments: Optional[List[str]] = None) -> int:
    options = _parser().parse_args(arguments)
    try:
        return options.run(options)
    except (FigError, LookupError) as error:
        print(error, file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fig.py", description="Keep research figures reproducible.")
    commands = parser.add_subparsers(required=True, metavar="command")

    command = commands.add_parser("save", help="check a figure and keep it as a new version")
    command.add_argument("folders", nargs="+", type=Path, metavar="folder", help="draft or figure folder")
    command.add_argument("--to", type=Path, metavar="folder", help="the figure folder that a draft belongs to")
    command.add_argument("-m", "--note", default="", help="what is new in this version")
    command.set_defaults(run=_save)

    command = commands.add_parser("old", help="list the versions of a figure, or fetch one as a draft")
    command.add_argument("figure", help='figure folder or number, like "Fig 2b"')
    command.add_argument("version", nargs="?", type=int, help="leave out to list them")
    command.set_defaults(run=_old)

    command = commands.add_parser("export", help="build the submission package from all numbered figures")
    command.add_argument("--to", type=Path, metavar="folder", help=f"default: {EXPORTS}/<date>")
    command.set_defaults(run=_export)
    return parser


def _save(options: argparse.Namespace) -> int:
    if options.to and len(options.folders) > 1:
        raise FigError("--to takes one draft at a time")
    failed = 0
    for folder in options.folders:
        source = folder.resolve()
        root = find_root(source)
        try:
            _report(save(root, source, options.to.resolve() if options.to else source, options.note))
        except FigError as error:
            print(error, file=sys.stderr)
            failed += 1
    for problem in read_numbers(root)[1]:
        print(f"Note: {problem}")
    return 1 if failed else 0


def _report(saved: Saved) -> None:
    if not saved.changed:
        print(f"{_short(saved.folder)} is the same as version {saved.version}, nothing to save")
    elif saved.version == 1:
        print(f"Saved {_short(saved.folder)} as version 1")
    else:
        print(f"Saved {_short(saved.folder)} as version {saved.version} (changed: {', '.join(saved.changed)})")
    print(f"  {', '.join(saved.labels)}" if saved.labels else f"  no figure number yet ({NUMBERS})")
    for notice in saved.notices:
        print(f"Note: {notice}")


def _old(options: argparse.Namespace) -> int:
    root = find_root(Path(options.figure))
    folder = Path(options.figure).resolve()
    versions = History(root).versions(folder)
    if not versions and not folder.is_dir():
        folder = find_figure(root, find_number(root, options.figure)).folder
        versions = History(root).versions(folder)
    if not versions:
        raise FigError(f"{_short(folder)} has no saved versions")

    if options.version is None:
        for version in reversed(versions):
            print(f"{version.number:3}  {version.date}  {version.note}")
        return 0
    if not 1 <= options.version <= len(versions):
        raise FigError(f"{_short(folder)} has versions 1 to {len(versions)}")
    draft = fetch(root, folder, versions[options.version - 1])
    print(f"Version {options.version} is now in {_short(draft)}; {_short(folder)} is unchanged. To bring it back:\n"
          f"  fig.py save {shlex.quote(_short(draft))} --to {shlex.quote(_short(folder))}")
    return 0


def _export(options: argparse.Namespace) -> int:
    root = find_root(Path.cwd())
    exported = export(root, options.to.resolve() if options.to else _new_folder(root / EXPORTS))
    print(f"Exported {exported.pictures} pictures to {_short(exported.folder)}")
    for notice in exported.notices:
        print(f"Note: {notice}")
    return 0


def _new_folder(parent: Path) -> Path:
    """2026-01-31, then 2026-01-31-2, ..."""
    today = datetime.date.today().isoformat()
    folder, count = parent / today, 1
    while folder.exists():
        count += 1
        folder = parent / f"{today}-{count}"
    return folder


def _short(path: Path) -> str:
    return os.path.relpath(path)
