"""Keep a figure: check it, put it in its folder, and save a version."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import List

from . import FigError
from .history import UNCHECKED, History, Version
from .numbering import find_entries
from .project import DRAFTS, is_draft, make_drafts_folder
from .record import README, TEMPLATE, Figure, folder_files, read_figures
from .redraw import check_all


@dataclass(frozen=True)
class Saved:
    folder: Path
    version: int
    changed: List[str]      # empty when the folder already was as saved
    labels: List[str]       # figure numbers that point at this folder
    notices: List[str]      # nothing wrong, but worth knowing


def save(root: Path, source: Path, target: Path, note: str = "") -> Saved:
    """Save `source` as the new version of the figure folder `target`.

    They are the same folder when a figure is saved where it is. Nothing in `target` changes unless
    every check passes.
    """
    if not source.is_dir():
        raise FigError(f"there is no folder {source}")
    _require_figure_folder(root, target)
    figures = read_figures(source)
    if not figures:
        raise FigError(f"{source / README} has no figure block. Add one per plotting script:\n\n{TEMPLATE}")
    result = check_all(root, figures, target)
    if result.problems:
        raise FigError("not saved, the figure folder was left as it is\n" + "\n".join(result.problems))

    history = History(root)
    names = folder_files(figures)
    if source != target:
        _replace(history, source, target, figures, names)
    changed = history.save(target, names, note)
    labels = [entry.label for entry in find_entries(root, target)]
    return Saved(target, len(history.versions(target)), changed, labels, result.notices)


def fetch(root: Path, folder: Path, version: Version) -> Path:
    """Put an old version into the drafts folder, leaving the figure folder alone."""
    draft = make_drafts_folder(root) / f"{folder.name}-v{version.number}"
    if draft.exists():
        raise FigError(f"{draft} already exists; delete or rename it first")
    History(root).extract(folder, version, draft)
    return draft


def _require_figure_folder(root: Path, folder: Path) -> None:
    if is_draft(root, folder):
        raise FigError(f"{folder} is in {DRAFTS}/. Say where the figure belongs: --to <folder>")
    if root not in folder.parents:
        raise FigError(f"{folder} is not a folder inside the project {root}. "
                       "Run this from the top folder of the project")


def _replace(history: History, source: Path, target: Path, figures: List[Figure], names: List[str]) -> None:
    """Copy the files over. Whatever this overwrites or removes is in the history first."""
    # Pictures in formats that the new version no longer has would show the old state
    stale = [name for figure in figures for picture in figure.pictures
             for name in Figure(target, figure.fields).picture_files(picture) if name not in names]
    known = folder_files(read_figures(target))
    present = [name for name in dict.fromkeys(known + names + stale) if (target / name).is_file()]
    if present:
        history.save(target, present, UNCHECKED)
    for name in stale:
        (target / name).unlink()
    for name in names:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, target / name)
