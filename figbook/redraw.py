"""Draw a figure again from what its README lists, and compare it with the kept picture."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from . import first_few
from .history import History
from .png import same_picture, software_change
from .privacy import hide_paths_in_bytes, outside_paths
from .project import DRAFTS, make_drafts_folder, make_executable
from .record import REQUIRED, Figure, field_label, is_inside
from .tables import is_table, read_table


@dataclass
class Result:
    problems: List[str] = field(default_factory=list)       # what keeps a figure from being reproducible
    notices: List[str] = field(default_factory=list)        # nothing wrong, but worth knowing
    # Pictures that only new software draws differently, with the change of software if it is known
    aged: Dict[str, str] = field(default_factory=dict)


def check_all(root: Path, figures: Sequence[Figure], kept_in: Optional[Path] = None,
              drawn: Optional[Path] = None) -> Result:
    """Check several figures at once. Each problem says which folder it is about.

    `kept_in` is the figure folder that the figures are drafts of. With `drawn`, the pictures to
    submit are collected there under the path of their folder.
    """
    history = History(root)

    def where(figure: Figure) -> str:
        return Path(os.path.relpath(figure.folder, root)).as_posix()

    def compare(figure: Figure) -> Path:
        return root / DRAFTS / "redrawn" / where(figure).replace("/", "_")

    def check_one(figure: Figure) -> Result:
        return check(figure, compare(figure), lambda: history.passed(figure, kept_in or figure.folder),
                     drawn and drawn / where(figure))

    for figure in figures:
        shutil.rmtree(compare(figure), ignore_errors=True)       # from an earlier check
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(zip(map(where, figures), pool.map(check_one, figures)))
    if (root / DRAFTS).is_dir():
        make_drafts_folder(root)
    problems = [f"{place}: {problem}" for place, result in results for problem in result.problems]
    aged = {f"{place}/{picture}": change for place, result in results for picture, change in result.aged.items()}
    return Result(problems, [_explain(aged)] if aged else [])


def _explain(aged: Dict[str, str]) -> str:
    changes = "; ".join(sorted(set(filter(None, aged.values())))) or "plotting software or fonts"
    return (f"{len(aged)} picture{'s' * (len(aged) > 1)} would look a little different if drawn again, because of the "
            f"software on this computer ({changes}). Nothing else changed since the check, so what you kept stays: "
            + first_few(list(aged)))


def check(figure: Figure, compare: Path, passed_before: Callable[[], bool] = lambda: False,
          drawn: Optional[Path] = None) -> Result:
    """Find everything that keeps this figure from being reproducible.

    A redrawn picture that differs is left in the folder `compare` for the user to look at, unless
    the same figure has `passed_before`. With `drawn`, the pictures to submit are copied there.
    """
    problems = _incomplete(figure)
    if problems:
        return Result(problems)     # a redraw would only repeat these in a less readable way
    result = _redraw(figure, compare, passed_before, drawn) if figure.command else Result()
    result.problems = _unclear_tables(figure) + result.problems
    return result


def stage(figure: Figure, target: Path, names: List[str]) -> None:
    """Copy files of a figure to another folder, with absolute paths hidden in text files."""
    for name in names:
        if not is_inside(name):
            raise ValueError(f"refusing to copy a file from outside the figure folder: {name}")
        copy = target / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(hide_paths_in_bytes((figure.folder / name).read_bytes()))
        if os.access(figure.folder / name, os.X_OK):
            make_executable(copy)


def make_picture_folders(figure: Figure, target: Path) -> List[Path]:
    """Create the folders that the script draws into. Returns those that did not exist."""
    folders = [folder for folder in {(target / picture).parent for picture in figure.pictures} if not folder.is_dir()]
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
    return folders


def _incomplete(figure: Figure) -> List[str]:
    problems = [f'the README does not fill in "{field_label(key)}"' for key in REQUIRED if not figure[key]]
    for name in figure.data:
        if not is_inside(name):
            problems.append(f"{name} is outside the figure folder: keep a copy of the plot data in it")
        elif not (figure.folder / name).is_file():
            problems.append(f"{name} is listed as plot data but does not exist")
    for picture in figure.pictures:
        if figure.command and f"{picture}.png" not in figure.picture_files(picture):
            problems.append(f"{picture}.png does not exist: save a PNG next to the PDF, it is what gets compared")
        elif not figure.picture_files(picture):
            problems.append(f"there is no picture named {picture}")
    problems += [f"{name} is a link, so its content would not be saved: replace it with a copy"
                 for name in figure.files if (figure.folder / name).is_symlink()]
    if figure.command and not figure.scripts:
        problems.append(f"the redraw command names no script in this folder: {figure.command}")
    return problems


def _unclear_tables(figure: Figure) -> List[str]:
    tables = {name: read_table(figure.folder / name) for name in figure.data if is_table(Path(name))}
    return [f"{name} {table.problem}" for name, table in tables.items() if table.problem]


def _redraw(figure: Figure, compare: Path, passed_before: Callable[[], bool], drawn: Optional[Path]) -> Result:
    with tempfile.TemporaryDirectory(prefix="figbook-") as temp:
        workspace = Path(temp)
        stage(figure, workspace, figure.scripts + figure.data)
        make_picture_folders(figure, workspace)
        error = _run(figure.command or "", workspace)
        if error:
            return Result(["\n".join([f"redraw failed: {error}", *_hints(figure, error)])])
        result = Result([problem for picture in figure.pictures for problem in _not_drawn(figure, picture, workspace)])
        different = _different(figure, workspace)
        # The same files made this very picture before, so only the software can have changed. How
        # far the pictures are apart says nothing: new fonts alter more pixels than a lost data point
        if different and passed_before():
            result.aged = different
        else:
            result.problems += [_leave(figure, picture, change, workspace, compare)
                                for picture, change in different.items()]
        best = Figure(figure.folder if result.aged else workspace, figure.fields)
        if drawn:
            for name in (name for picture in figure.pictures for name in best.picture_files(picture)):
                _copy(best.folder / name, drawn / name)
        return result


def _not_drawn(figure: Figure, picture: str, workspace: Path) -> List[str]:
    """Only PNG files can be compared, so every other format must at least come from the script."""
    return [f"{name} is not drawn by the redraw command, so it may be out of date: "
            "let the script write it, or delete it"
            for name in figure.picture_files(picture) if not (workspace / name).is_file()]


def _different(figure: Figure, workspace: Path) -> Dict[str, str]:
    """The pictures that came out differently, with the change of software if it is known."""
    pairs = {picture: (figure.folder / f"{picture}.png", workspace / f"{picture}.png") for picture in figure.pictures}
    return {picture: software_change(kept, redrawn) for picture, (kept, redrawn) in pairs.items()
            if redrawn.is_file() and not same_picture(kept, redrawn)}


def _leave(figure: Figure, picture: str, change: str, workspace: Path, compare: Path) -> str:
    """Put a redrawn picture where the user can look at it, and say so."""
    redrawn = compare / f"{picture}.png"
    _copy(workspace / f"{picture}.png", redrawn)
    lines = [f"{picture} differs from what its script draws now",
             f"  kept:    {figure.folder / picture}.png", f"  redrawn: {redrawn}"]
    if change:
        lines.append(f"  The software changed as well ({change}), which alters every picture a little. But no saved "
                     "version has exactly these files, so it may not be the only reason")
    return "\n".join(lines)


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def _run(command: str, folder: Path) -> str:
    """Run the redraw command. Returns the last line of the error, or "" when it worked."""
    # Agg: a script that calls plt.show() must not open a window and wait
    env = {"MPLBACKEND": "Agg", **os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run(command, shell=True, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if done.returncode == 0:
        return ""
    lines = done.stderr.decode("utf-8", errors="replace").strip().splitlines()
    error = lines[-1].strip() if lines else f"exit code {done.returncode}"
    if done.returncode == 127:      # what shells return for an unknown program
        error += " (write the full path of the program in the redraw command)"
    return error


def _hints(figure: Figure, error: str) -> List[str]:
    """Point at the likely cause: a path outside the folder, or a file missing from the README."""
    hints = []
    for script in figure.scripts:
        text = (figure.folder / script).read_text(encoding="utf-8", errors="replace")
        hints += [f"  {script} line {number} uses {path}: put the data the figure needs in this folder instead"
                  for number, path in outside_paths(text)]
    listed = set(figure.files)
    for path in sorted(figure.folder.rglob("*")):
        name = os.path.relpath(path, figure.folder)
        module = path.suffix == ".py" and f"'{path.stem}'" in error
        if path.is_file() and name not in listed and (module or path.name in error):
            hints.append(f'  {name} is in this folder but not listed under "{field_label("data")}"')
    return hints
