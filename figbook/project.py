"""The fixed places in a project, and how to find its root."""
from __future__ import annotations

from pathlib import Path

NUMBERS = "figures.txt"
HISTORY = ".fighistory"
DRAFTS = "fig-draft"
EXPORTS = "fig-export"


def find_root(folder: Path) -> Path:
    """Walk up from a figure folder to the project root; without any marker, use the current
    directory."""
    folder = folder.resolve()
    for parent in (folder, *folder.parents):
        if (parent / NUMBERS).is_file() or (parent / HISTORY).is_dir():
            return parent
        if parent.name == DRAFTS:
            return parent.parent
    return Path.cwd()


def is_draft(root: Path, folder: Path) -> bool:
    return (root / DRAFTS).resolve() in folder.resolve().parents


def make_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | 0o100)


def make_drafts_folder(root: Path) -> Path:
    """The drafts folder ignores itself, so it never shows up in the user's own repository."""
    drafts = root / DRAFTS
    drafts.mkdir(exist_ok=True)
    ignore = drafts / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    return drafts
